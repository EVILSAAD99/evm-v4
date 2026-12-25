# EVM V4 updated starter
Use an already configured Incus or LXD host. Run bash install.sh, edit .env, enable Message Content Intent in Discord, then run .venv/bin/python bot.py. Keep the token private. Use a dedicated approved deployment role (blank means owner/admin only). No guild restriction; admin IDs and VPS ownership are global across servers. Only the owner can grant/revoke bot admins. MAX_VPS is the global container count; one container per user. DEFAULT_RAM and DEFAULT_DISK are GiB; DEFAULT_CPU is cores. Restart after changing .env.

Commands: $deploy (OS menu), $manage, $create @member (OS menu), $delete @member CONFIRM, $vpslist, $admin @member, $admin-remove @member, $admin-list.

Existing installations: back up evm.db and .env, replace bot.py, add the new resource settings, remove GUILD_ID, and restart. Do not replace your database. Image aliases and disk quotas depend on the configured backend and storage pool. No public SSH tunnels, SSHX, or multi-node functionality in this starter. Syntax checked only; live deployment not tested.
