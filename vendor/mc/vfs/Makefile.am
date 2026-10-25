SUBDIRS = extfs


DIST_SUBDIRS = extfs
AM_CFLAGS = $(GLIB_CFLAGS)


BASICFILES = 			\
	cpio.c			\
	direntry.c		\
	extfs.c 		\
	gc.c	 		\
	local.c 		\
	tar.c			\
	sfs.c			\
	utilvfs.c		\
	vfs.c

VFSHDRS = 			\
	gc.h	 		\
	local.h			\
	utilvfs.h		\
	vfs.h			\
	vfs-impl.h		\
	xdirentry.h

UNDELFILES = undelfs.c
if USE_UNDEL_FS
UNDEL_FILES = $(UNDELFILES)
endif

NONETFILES = $(BASICFILES) $(UNDEL_FILES)

EXTRA_DIST = ChangeLog HACKING README README.fish \
	$(VFSHDRS) $(BASICFILES) $(UNDELFILES)

if USE_VFS
noinst_LIBRARIES = libvfs-mc.a
else
noinst_LIBRARIES =
endif

libvfs_mc_a_SOURCES = $(NONETFILES)