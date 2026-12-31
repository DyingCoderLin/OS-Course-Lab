/* Run before any real mounts or clients exist. */
static void check_mount_resolution(void)
{
        static const struct {
                const char *path, *mount;
                int skip;
        } cases[] = {
                { "/etc/a", "/", 0 },
                { "/mnt/file", "/mnt", 4 },
                { "/mnt/data/x", "/mnt/data", 9 },
                { "/mnt/data", "/mnt/data", 9 },
                { "/mnt/database", "/mnt", 4 },
                { "/mnt2/file", "/", 0 },
        };
        static struct fsm_request req;
        bool lookup = true, reply = true;
        set_mount_point("/mnt/data", 9, 3);
        set_mount_point("/mnt", 4, 2);
        set_mount_point("/", 1, 1);
        for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); ++i) {
                memset(&req, 0, sizeof(req));
                memset(req.mount_path, '?', sizeof(req.mount_path));
                req.mount_path_len = -1;
                strcpy(req.path, cases[i].path);
                struct mount_point_info_node *mp = resolve_mount(&req);
                if (!mp || strcmp(mp->path, cases[i].mount))
                        lookup = false;
                if (strncmp(req.mount_path, cases[i].mount, sizeof(req.mount_path))
                    || req.mount_path_len != cases[i].skip)
                        reply = false;
        }
        remove_mount_point("/mnt/data");
        remove_mount_point("/mnt");
        remove_mount_point("/");
        if (lookup)
                printf("FSM lookup passed\n");
        if (lookup && reply)
                printf("FSM reply passed\n");
}
