// SPDX-License-Identifier: MIT
/* two profiling functions of glibc that musl does not have; nothing is profiled */
void monstartup(unsigned long a, unsigned long b) { }
void _mcleanup(void) { }
/* and two small helpers */
typedef unsigned long size_t; typedef unsigned int wchar_t_;
char *realpath(const char *, char *);
wchar_t_ *wmemcpy(wchar_t_ *, const wchar_t_ *, size_t);
char *canonicalize_file_name(const char *p) { return realpath(p, 0); }
wchar_t_ *wmempcpy(wchar_t_ *d, const wchar_t_ *s, size_t n) { return wmemcpy(d, s, n) + n; }
