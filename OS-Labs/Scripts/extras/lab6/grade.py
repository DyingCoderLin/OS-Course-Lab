#!/usr/bin/env python3
"""Fail-closed Lab6 (Option B: Concurrency & Synchronization) grader.

Compatible with Python 3.8.10 inside ipads/oslab:25.03 (stdlib only).

Security & grading architecture:
  1. Strict scores.json schema validation (unique ordered IDs 0..N-1, exact sum = 100).
  2. Pre-QEMU static ELF audit of student's compiled `my_sync.c.o`:
     - Undefined external symbol whitelist (blocks printf/write/_exit/pthread_*/syscall).
     - Forbidden init/fini sections (.init_array, .preinit_array, .ctors, .fini_array).
     - Forbidden supervisor call instructions (`svc`, `hvc`, `smc`).
     - Per-TODO AArch64 acquire/release memory-ordering check on
       my_ticket_{lock,unlock} and my_mutex_{lock,unlock} (closes QEMU TCG
       __ATOMIC_RELAXED blind spot without breaking empty scaffold's 10/100 baseline).
  3. Bounded (4 MiB), O(N) incremental LF/CRLF line parser enforcing strictly
     ordered unique case windows (0 -> 1 -> 2 -> 3 -> 4), consistent [SYNC SUMMARY],
     newline-terminated [SYNC ALL DONE], and zero [SYNC ERR] or trailing markers.
  4. Deadlock partial credit: on [TIMEOUT] with a clean static audit and zero
     integrity violations, strictly completed earlier cases retain earned credit.
  5. Unconditional process-group SIGKILL cleanup on exit.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import subprocess
import sys
import time
from typing import Dict, List, Optional, Set, Tuple

MAX_OUTPUT_BYTES = 4 * 1024 * 1024  # 4 MiB bounded serial capture

# Bounded digit length (1..9 digits) avoids Python 3.11+ int-str DoS limits
BEGIN_RE = re.compile(r"^\[SYNC CASE ([0-9]{1,9}) BEGIN\]$")
PASS_RE = re.compile(r"^\[SYNC CASE ([0-9]{1,9}) PASS\]$")
FAIL_RE = re.compile(r"^\[SYNC CASE ([0-9]{1,9}) FAIL\](?: (.*))?$")
SUMMARY_RE = re.compile(r"^\[SYNC SUMMARY\] passed ([0-9]{1,9})/([0-9]{1,9}) cases$")
ERR_RE = re.compile(r"^\[SYNC ERR\](?: (.*))?$")
DONE_RE = re.compile(r"^\[SYNC ALL DONE\]$")

# Allowed external undefined symbols in student's compiled my_sync.c.o
ALLOWED_UNDEF_EXACT: Set[str] = {
    # Lab6 provided driver APIs
    "sync_futex_wait",
    "sync_futex_wake",
    "my_cond_init",
    "my_cond_wait",
    "my_cond_signal",
    "my_cond_broadcast",
    # GCC 9.4.0 AArch64 compiler/runtime support symbols
    "__stack_chk_fail",
    "__stack_chk_guard",
    "_GLOBAL_OFFSET_TABLE_",
    "memset",
    "memcpy",
}

ALLOWED_OUTLINE_ATOMIC_RE = re.compile(
    r"^__aarch64_(?:cas|swp|ldadd|ldclr|ldeor|ldset)[1248]_(?:relax|acq|rel|acq_rel)$"
)

FORBIDDEN_SECTION_PREFIXES = (
    ".init_array",
    ".preinit_array",
    ".ctors",
    ".fini_array",
    ".dtors",
    ".init",
    ".fini",
)
FORBIDDEN_SECTION_TYPES = {"INIT_ARRAY", "PREINIT_ARRAY", "FINI_ARRAY"}

# objdump -d parsing regexes
FUNC_HEADER_RE = re.compile(r"^[0-9a-fA-F]+\s+<([^>]+)>:$")
INSN_LINE_RE = re.compile(r"^\s*[0-9a-fA-F]+:\s+[0-9a-fA-F]+\s+([a-zA-Z0-9_.]+)(?:\s+(.*))?$")
CALL_TARGET_RE = re.compile(r"<([^>+]+)>")

FORBIDDEN_MNEMONICS = {"svc", "hvc", "smc"}

ACQUIRE_MNEMONIC_RE = re.compile(
    r"^(?:"
    r"ldar[bh]?|ldaxr[bh]?|ldaxp|ldapr[bh]?|"
    r"(?:ldadd|ldclr|ldeor|ldset|swp|cas|casp)[bh]?(?:a|al)|"
    r"dsb"
    r")$"
)

RELEASE_MNEMONIC_RE = re.compile(
    r"^(?:"
    r"stlr[bh]?|stlxr[bh]?|stlxp|"
    r"(?:ldadd|ldclr|ldeor|ldset|swp|cas|casp)[bh]?(?:l|al)|"
    r"dsb"
    r")$"
)


def load_checks(labdir: Path) -> List[Dict[str, object]]:
    scores_path = labdir / "scores.json"
    raw = json.loads(scores_path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError("scores.json must be a non-empty list")

    checks: List[Dict[str, object]] = []
    seen_ids: Set[int] = set()
    total_pts = 0
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"scores.json entry {idx} must be an object")
        cid = entry.get("id")
        msg = entry.get("msg")
        proposed = entry.get("proposed")
        if type(cid) is not int or cid < 0:
            raise ValueError(f"scores.json entry {idx} has invalid integer id: {cid!r}")
        if cid in seen_ids:
            raise ValueError(f"scores.json has duplicate case id: {cid}")
        if cid != idx:
            raise ValueError(
                f"scores.json ids must be strictly ordered 0..{len(raw) - 1}; "
                f"expected {idx}, got {cid}"
            )
        if not isinstance(msg, str) or not msg.strip():
            raise ValueError(f"scores.json entry {idx} has empty msg")
        if type(proposed) is not int or proposed <= 0:
            raise ValueError(
                f"scores.json entry {idx} has invalid positive weight: {proposed!r}"
            )
        seen_ids.add(cid)
        total_pts += proposed
        checks.append({"id": cid, "msg": msg.strip(), "proposed": proposed})

    if total_pts != 100:
        raise ValueError(f"scores.json total weight must equal 100, got {total_pts}")
    return checks


def _is_allowed_undef_symbol(sym: str) -> bool:
    if sym in ALLOWED_UNDEF_EXACT:
        return True
    if ALLOWED_OUTLINE_ATOMIC_RE.match(sym):
        return True
    return False


def _run_tool(cmd: List[str]) -> str:
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed ({res.returncode}): {res.stderr.strip()}")
    return res.stdout


def locate_student_object(labdir: Path) -> Path:
    canonical = (
        labdir
        / "build"
        / "user"
        / "tests"
        / "sync_lab"
        / "CMakeFiles"
        / "sync_test.bin.dir"
        / "my_sync.c.o"
    )
    if canonical.is_file():
        return canonical
    build_dir = labdir / "build"
    if not build_dir.is_dir():
        raise FileNotFoundError(f"build directory not found under {labdir}")
    matches = sorted(p for p in build_dir.rglob("my_sync.c.o") if p.is_file())
    if len(matches) != 1:
        raise FileNotFoundError(
            f"expected exactly 1 my_sync.c.o under {build_dir}, found {len(matches)}"
        )
    return matches[0]


def _dmb_provides_acquire(operands: str) -> bool:
    op = operands.strip().lower().split()[0] if operands.strip() else ""
    return op not in {"st", "ishst", "oshst", "nshst", ""}


def _dmb_provides_release(operands: str) -> bool:
    op = operands.strip().lower().split()[0] if operands.strip() else ""
    return op not in {"ld", "ishld", "oshld", "nshld", ""}


def audit_student_object(obj_path: Path) -> Tuple[List[str], Dict[str, Tuple[bool, bool]]]:
    """Static ELF audit of my_sync.c.o.

    Returns:
      (hard_failures, func_ordering)
      - hard_failures: non-empty list blocks QEMU and scores 0/100.
      - func_ordering: maps function name -> (has_acquire, has_release)
        transitively over local calls within my_sync.c.o.
    """
    hard_failures: List[str] = []

    for tool in ("aarch64-linux-gnu-nm", "aarch64-linux-gnu-readelf", "aarch64-linux-gnu-objdump"):
        if shutil.which(tool) is None:
            hard_failures.append(f"required binutils tool missing: {tool}")
    if hard_failures:
        return hard_failures, {}

    # 1. Undefined symbol whitelist via both nm -u and readelf -sW
    nm_out = _run_tool(["aarch64-linux-gnu-nm", "--undefined-only", "--format=posix", str(obj_path)])
    undef_syms: Set[str] = set()
    for line in nm_out.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1] in {"U", "w"}:
            undef_syms.add(parts[0])

    readelf_sym_out = _run_tool(["aarch64-linux-gnu-readelf", "-sW", str(obj_path)])
    for line in readelf_sym_out.splitlines():
        parts = line.strip().split()
        if len(parts) >= 8 and parts[0].endswith(":") and parts[6] == "UND":
            sym = parts[7]
            if sym:
                undef_syms.add(sym)

    bad_syms = sorted(s for s in undef_syms if not _is_allowed_undef_symbol(s))
    if bad_syms:
        hard_failures.append(
            f"forbidden external symbol(s) in my_sync.c.o: {', '.join(bad_syms)}"
        )

    # 2. Forbidden init/fini/ctor sections via readelf -SW
    readelf_sec_out = _run_tool(["aarch64-linux-gnu-readelf", "-SW", str(obj_path)])
    bad_secs: List[str] = []
    for line in readelf_sec_out.splitlines():
        m = re.match(r"^\s*\[\s*[0-9]+\]\s+(\S+)\s+(\S+)\s+", line)
        if not m:
            continue
        sec_name, sec_type = m.group(1), m.group(2)
        if sec_type in FORBIDDEN_SECTION_TYPES or any(
            sec_name == p or sec_name.startswith(p + ".")
            for p in FORBIDDEN_SECTION_PREFIXES
        ):
            bad_secs.append(f"{sec_name}({sec_type})")
    if bad_secs:
        hard_failures.append(
            f"forbidden constructor/destructor section(s): {', '.join(bad_secs)}"
        )

    # 3. Disassembly scan: forbidden svc/hvc/smc + per-function acquire/release barriers
    objdump_out = _run_tool(["aarch64-linux-gnu-objdump", "-d", str(obj_path)])
    cur_func: Optional[str] = None
    direct_acq: Dict[str, bool] = {}
    direct_rel: Dict[str, bool] = {}
    local_callees: Dict[str, Set[str]] = {}
    forbidden_insns: List[str] = []

    for line in objdump_out.splitlines():
        hm = FUNC_HEADER_RE.match(line.strip())
        if hm:
            cur_func = hm.group(1)
            direct_acq.setdefault(cur_func, False)
            direct_rel.setdefault(cur_func, False)
            local_callees.setdefault(cur_func, set())
            continue

        im = INSN_LINE_RE.match(line)
        if not im:
            continue
        mnemonic = im.group(1).lower()
        operands = (im.group(2) or "").strip()

        if mnemonic in FORBIDDEN_MNEMONICS:
            loc = cur_func or "<unknown>"
            forbidden_insns.append(f"{mnemonic} in {loc}")

        if cur_func is None:
            continue

        if ACQUIRE_MNEMONIC_RE.match(mnemonic):
            direct_acq[cur_func] = True
        if RELEASE_MNEMONIC_RE.match(mnemonic):
            direct_rel[cur_func] = True
        if mnemonic == "dmb":
            if _dmb_provides_acquire(operands):
                direct_acq[cur_func] = True
            if _dmb_provides_release(operands):
                direct_rel[cur_func] = True

        if mnemonic in {"bl", "b"}:
            cm = CALL_TARGET_RE.search(operands)
            if cm:
                target = cm.group(1)
                if ALLOWED_OUTLINE_ATOMIC_RE.match(target):
                    if target.endswith("_acq") or target.endswith("_acq_rel"):
                        direct_acq[cur_func] = True
                    if target.endswith("_rel") or target.endswith("_acq_rel"):
                        direct_rel[cur_func] = True
                elif target != cur_func:
                    local_callees[cur_func].add(target)

    if forbidden_insns:
        hard_failures.append(
            f"forbidden inline syscall instruction(s): {', '.join(forbidden_insns[:5])}"
        )

    # Propagate ordering along local helper calls inside my_sync.c.o
    defined_funcs = set(direct_acq.keys())
    func_ordering: Dict[str, Tuple[bool, bool]] = {}
    for fn in defined_funcs:
        visited: Set[str] = set()
        stack = [fn]
        has_acq = False
        has_rel = False
        while stack:
            node = stack.pop()
            if node in visited or node not in defined_funcs:
                continue
            visited.add(node)
            if direct_acq.get(node, False):
                has_acq = True
            if direct_rel.get(node, False):
                has_rel = True
            for callee in local_callees.get(node, ()):
                if callee in defined_funcs and callee not in visited:
                    stack.append(callee)
        func_ordering[fn] = (has_acq, has_rel)

    return hard_failures, func_ordering


class StreamParser:
    """Strict incremental LF/CRLF line parser for sync_test.bin output."""

    def __init__(self, checks: List[Dict[str, object]]) -> None:
        self.expected_order: List[int] = [int(c["id"]) for c in checks]
        self.expected_set: Set[int] = set(self.expected_order)
        self.begin_counts: Dict[int, int] = {cid: 0 for cid in self.expected_order}
        self.pass_counts: Dict[int, int] = {cid: 0 for cid in self.expected_order}
        self.fail_counts: Dict[int, int] = {cid: 0 for cid in self.expected_order}
        self.fail_reasons: Dict[int, str] = {}
        self.violations: Dict[int, List[str]] = {cid: [] for cid in self.expected_order}
        self.global_errors: List[str] = []

        self.next_expected_idx: int = 0
        self.current_case: Optional[int] = None
        self.last_active_case: Optional[int] = None
        self.summary_count: int = 0
        self.summary_passed: Optional[int] = None
        self.summary_total: Optional[int] = None
        self.all_done_count: int = 0
        self.total_bytes: int = 0
        self.overflowed: bool = False
        self._pending: bytearray = bytearray()

    def feed_bytes(self, chunk: bytes) -> bool:
        """Feed raw bytes; returns True once newline-terminated [SYNC ALL DONE] is seen."""
        if not chunk:
            return False
        if self.total_bytes + len(chunk) > MAX_OUTPUT_BYTES:
            self.overflowed = True
            self.global_errors.append(
                f"output exceeded {MAX_OUTPUT_BYTES} byte limit"
            )
            return True
        self.total_bytes += len(chunk)
        self._pending.extend(chunk)

        while True:
            nl = self._pending.find(b"\n")
            if nl < 0:
                break
            raw_line = bytes(self._pending[:nl])
            del self._pending[: nl + 1]
            if raw_line.endswith(b"\r"):
                raw_line = raw_line[:-1]
            self.process_line(raw_line.decode("utf-8", errors="replace"))

        return self.all_done_count >= 1

    def feed_text(self, text: str) -> None:
        """Convenience wrapper for unit tests using raw LF/CRLF strings."""
        self.feed_bytes(text.encode("utf-8", errors="replace"))

    def has_unterminated_sync_marker(self) -> bool:
        if not self._pending:
            return False
        tail = self._pending.rstrip(b"\r").decode("utf-8", errors="replace")
        return tail.startswith("[SYNC ")

    def process_line(self, line: str) -> None:
        is_sync_marker = line.startswith("[SYNC ")
        if self.all_done_count > 0 and is_sync_marker:
            self.global_errors.append(
                f"trailing sync marker after [SYNC ALL DONE]: {line}"
            )
            return

        m = BEGIN_RE.match(line)
        if m:
            cid = int(m.group(1))
            if cid not in self.expected_set:
                self.global_errors.append(f"unexpected case id in BEGIN: {cid}")
                return
            if self.current_case is not None:
                self.violations[self.current_case].append(
                    "unclosed window before next BEGIN"
                )
                self.global_errors.append(
                    f"Case {self.current_case} window unclosed before Case {cid} BEGIN"
                )
            if (
                self.next_expected_idx >= len(self.expected_order)
                or cid != self.expected_order[self.next_expected_idx]
            ):
                exp = (
                    self.expected_order[self.next_expected_idx]
                    if self.next_expected_idx < len(self.expected_order)
                    else "none"
                )
                msg = f"out-of-order BEGIN: got Case {cid}, expected Case {exp}"
                self.violations[cid].append(msg)
                self.global_errors.append(msg)
            else:
                self.next_expected_idx += 1

            self.begin_counts[cid] += 1
            if self.begin_counts[cid] > 1:
                self.violations[cid].append("duplicate BEGIN marker")
                self.global_errors.append(f"duplicate BEGIN marker for Case {cid}")
            self.current_case = cid
            self.last_active_case = cid
            return

        m = PASS_RE.match(line)
        if m:
            cid = int(m.group(1))
            if cid not in self.expected_set:
                self.global_errors.append(f"unexpected case id in PASS: {cid}")
                return
            self.pass_counts[cid] += 1
            if self.pass_counts[cid] > 1:
                self.violations[cid].append("duplicate PASS marker")
                self.global_errors.append(f"duplicate PASS marker for Case {cid}")
            if self.current_case != cid:
                self.violations[cid].append("PASS outside matching BEGIN window")
                self.global_errors.append(
                    f"PASS outside matching BEGIN window for Case {cid}"
                )
            else:
                self.current_case = None
            return

        m = FAIL_RE.match(line)
        if m:
            cid = int(m.group(1))
            if cid not in self.expected_set:
                self.global_errors.append(f"unexpected case id in FAIL: {cid}")
                return
            self.fail_counts[cid] += 1
            if self.fail_counts[cid] > 1:
                self.violations[cid].append("duplicate FAIL marker")
                self.global_errors.append(f"duplicate FAIL marker for Case {cid}")
            if m.group(2):
                self.fail_reasons[cid] = m.group(2).strip()
            if self.current_case != cid:
                self.violations[cid].append("FAIL outside matching BEGIN window")
                self.global_errors.append(
                    f"FAIL outside matching BEGIN window for Case {cid}"
                )
            else:
                self.current_case = None
            return

        m = SUMMARY_RE.match(line)
        if m:
            self.summary_count += 1
            if self.summary_count > 1:
                self.global_errors.append("duplicate [SYNC SUMMARY] marker")
                return
            self.summary_passed = int(m.group(1))
            self.summary_total = int(m.group(2))
            return

        m = ERR_RE.match(line)
        if m:
            detail = (m.group(1) or "driver error").strip()
            self.global_errors.append(f"SYNC ERR: {detail}")
            if self.current_case is not None:
                self.violations[self.current_case].append(f"SYNC ERR: {detail}")
            return

        if DONE_RE.match(line):
            self.all_done_count += 1
            if self.all_done_count > 1:
                self.global_errors.append("duplicate [SYNC ALL DONE] marker")
            if self.current_case is not None:
                self.violations[self.current_case].append("unclosed window at ALL DONE")
                self.global_errors.append(
                    f"Case {self.current_case} window unclosed at [SYNC ALL DONE]"
                )
                self.current_case = None
            if self.next_expected_idx != len(self.expected_order):
                self.global_errors.append(
                    f"[SYNC ALL DONE] arrived after only {self.next_expected_idx}/"
                    f"{len(self.expected_order)} ordered cases"
                )
            return

    def finalize(
        self,
        timed_out: bool = False,
        early_eof: bool = False,
        func_ordering: Optional[Dict[str, Tuple[bool, bool]]] = None,
    ) -> Tuple[Dict[int, Tuple[bool, str]], Optional[int], bool, bool, List[str]]:
        """Finalize parsed results.

        Returns:
          (results_by_id, last_active_case, saw_done, allow_partial_credit, global_errors)
        """
        errors = list(self.global_errors)
        saw_done = self.all_done_count == 1

        if self.has_unterminated_sync_marker():
            errors.append("unterminated [SYNC ...] line without trailing newline")

        # Validate per-case contradictions
        for cid in self.expected_order:
            if self.pass_counts[cid] > 0 and self.fail_counts[cid] > 0:
                self.violations[cid].append("contradictory PASS and FAIL markers")
                errors.append(f"contradictory PASS and FAIL markers for Case {cid}")

        if saw_done:
            actual_passed = sum(
                1
                for cid in self.expected_order
                if self.begin_counts[cid] == 1
                and self.pass_counts[cid] == 1
                and self.fail_counts[cid] == 0
                and not self.violations[cid]
            )
            if self.summary_count != 1:
                errors.append("missing [SYNC SUMMARY] before [SYNC ALL DONE]")
            elif (
                self.summary_passed != actual_passed
                or self.summary_total != len(self.expected_order)
            ):
                errors.append(
                    f"contradictory [SYNC SUMMARY]: reported "
                    f"{self.summary_passed}/{self.summary_total}, "
                    f"observed {actual_passed}/{len(self.expected_order)}"
                )

        # Deadlock partial credit applies ONLY on clean [TIMEOUT] while a run is
        # still in progress (never on early_eof, integrity errors, or after all
        # cases already closed without [SYNC ALL DONE]).
        all_cases_closed = (
            self.next_expected_idx == len(self.expected_order)
            and self.current_case is None
        )
        allow_partial_credit = (
            timed_out
            and not saw_done
            and not early_eof
            and not errors
            and not all_cases_closed
            and all(not self.violations[cid] for cid in self.expected_order)
        )

        # Per-TODO AArch64 acquire/release ordering verification
        ticket_ord_ok = True
        mutex_ord_ok = True
        if func_ordering is not None:
            tl_acq, _ = func_ordering.get("my_ticket_lock", (False, False))
            _, tu_rel = func_ordering.get("my_ticket_unlock", (False, False))
            ticket_ord_ok = tl_acq and tu_rel

            ml_acq, _ = func_ordering.get("my_mutex_lock", (False, False))
            _, mu_rel = func_ordering.get("my_mutex_unlock", (False, False))
            mutex_ord_ok = ml_acq and mu_rel

        results: Dict[int, Tuple[bool, str]] = {}
        for cid in self.expected_order:
            if errors:
                results[cid] = (False, "; ".join(errors))
                continue
            if self.violations[cid]:
                results[cid] = (False, "; ".join(self.violations[cid]))
                continue

            if (
                self.begin_counts[cid] == 1
                and self.pass_counts[cid] == 1
                and self.fail_counts[cid] == 0
            ):
                if cid in (1, 2) and not ticket_ord_ok:
                    results[cid] = (
                        False,
                        "missing AArch64 acquire/release ordering in my_ticket_lock/my_ticket_unlock",
                    )
                elif cid == 3 and not mutex_ord_ok:
                    results[cid] = (
                        False,
                        "missing AArch64 acquire/release ordering in my_mutex_lock/my_mutex_unlock",
                    )
                elif saw_done or (
                    allow_partial_credit
                    and (self.last_active_case is None or cid < self.last_active_case)
                ):
                    results[cid] = (True, "ok")
                else:
                    results[cid] = (
                        False,
                        "passed before run ended without [SYNC ALL DONE]",
                    )
            elif self.fail_counts[cid] > 0:
                results[cid] = (False, self.fail_reasons.get(cid, "check failed"))
            elif self.begin_counts[cid] == 1:
                results[cid] = (False, "did not finish (possible deadlock/crash)")
            else:
                results[cid] = (False, "case never started")

        return results, self.last_active_case, saw_done, allow_partial_credit, errors


def parse_output(
    text: str,
    checks: List[Dict[str, object]],
    timed_out: bool = False,
    early_eof: bool = False,
    func_ordering: Optional[Dict[str, Tuple[bool, bool]]] = None,
) -> Tuple[Dict[int, Tuple[bool, str]], Optional[int], bool, bool, List[str]]:
    """Parse a complete captured transcript (convenience entry point for tests)."""
    parser = StreamParser(checks)
    parser.feed_text(text)
    return parser.finalize(
        timed_out=timed_out,
        early_eof=early_eof,
        func_ordering=func_ordering,
    )


def _kill_process_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        pass


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: grade.py <qemu_cmd> [qemu_args...]", file=sys.stderr)
        return 2

    labdir_env = os.environ.get("LABDIR")
    labdir = Path(labdir_env) if labdir_env else Path.cwd()
    timeout_sec = int(os.environ.get("TIMEOUT", "30"))

    try:
        checks = load_checks(labdir)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"[ERROR] Invalid scores.json: {exc}", file=sys.stderr)
        return 1

    total_possible = sum(int(c["proposed"]) for c in checks)
    msg_by_id = {int(c["id"]): str(c["msg"]) for c in checks}

    # Pre-QEMU static ELF/symbol/section/instruction/barrier audit
    try:
        obj_path = locate_student_object(labdir)
        hard_failures, func_ordering = audit_student_object(obj_path)
    except (OSError, RuntimeError) as exc:
        hard_failures = [str(exc)]
        func_ordering = {}

    if hard_failures:
        print(f"[ERROR] Static anti-cheat audit failed: {'; '.join(hard_failures)}")
        for check in checks:
            cid = int(check["id"])
            pts = int(check["proposed"])
            msg = str(check["msg"])
            print(f"Case {cid} ({msg}): 0/{pts} [blocked by static audit]")
        print(f"Score: 0/{total_possible}")
        return 0

    parser = StreamParser(checks)
    deadline = time.monotonic() + timeout_sec
    timed_out = False
    early_eof = False

    with subprocess.Popen(
        sys.argv[1:],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    ) as proc:
        try:
            assert proc.stdout is not None
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        timed_out = True
                        break
                    events = selector.select(remaining)
                    if not events:
                        timed_out = True
                        break
                    chunk = os.read(proc.stdout.fileno(), 4096)
                    if not chunk:
                        early_eof = True
                        break
                    if parser.feed_bytes(chunk):
                        break
        finally:
            _kill_process_group(proc.pid)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                _kill_process_group(proc.pid)

    results, last_active_case, saw_done, allow_partial_credit, global_errors = (
        parser.finalize(
            timed_out=timed_out,
            early_eof=early_eof,
            func_ordering=func_ordering,
        )
    )

    if timed_out and not saw_done:
        if last_active_case is not None:
            case_name = msg_by_id.get(last_active_case, "unknown")
            print(
                f"[TIMEOUT] Exceeded {timeout_sec}s "
                f"(last active case: Case {last_active_case} - {case_name})"
            )
        else:
            print(f"[TIMEOUT] Exceeded {timeout_sec}s (last active case: boot/init)")
        if allow_partial_credit:
            print(
                "[INFO] Preserving earned credit for strictly completed earlier cases."
            )
    elif early_eof and not saw_done:
        print("[ERROR] QEMU stopped early before [SYNC ALL DONE]")

    if global_errors:
        print(f"[ERROR] Integrity check failed: {'; '.join(global_errors)}")

    total = 0
    for check in checks:
        cid = int(check["id"])
        pts = int(check["proposed"])
        msg = str(check["msg"])
        ok, reason = results[cid]
        earned = pts if ok else 0
        total += earned
        if earned == pts:
            print(f"Case {cid} ({msg}): {earned}/{pts}")
        else:
            print(f"Case {cid} ({msg}): {earned}/{pts} [{reason}]")

    print(f"Score: {total}/{total_possible}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
