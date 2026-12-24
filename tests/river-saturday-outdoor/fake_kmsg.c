// SPDX-License-Identifier: MIT
// LD_PRELOAD for the host tests: a file named .../dev/kmsg seeks like the real device (linux/kernel/printk/printk.c, devkmsg_llseek):
// offsets give ESPIPE, start and end give 0, and asking for the position (SEEK_CUR) gives EINVAL.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/types.h>
#include <unistd.h>

static off64_t seek(int fd, off64_t offset, int whence)
{
	static off64_t (*real)(int, off64_t, int);
	char link[64], path[4096];
	ssize_t n;

	snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
	n = readlink(link, path, sizeof(path) - 1);
	path[n > 0 ? n : 0] = 0;
	if (n > 9 && !strcmp(path + n - 9, "/dev/kmsg")) {
		if (!offset && (whence == SEEK_SET || whence == SEEK_END || whence == SEEK_DATA))
			return 0;
		errno = offset ? ESPIPE : EINVAL;
		return -1;
	}
	if (!real)
		real = dlsym(RTLD_NEXT, "lseek64");
	return real(fd, offset, whence);
}

off64_t lseek64(int fd, off64_t offset, int whence) { return seek(fd, offset, whence); }
off_t lseek(int fd, off_t offset, int whence) { return seek(fd, offset, whence); }
