DIST_SUBDIRS = ru
SUBDIRS = $(DOC_LINGUAS)

man_MANS = mc.1 mcedit.1 mcview.1

pkgdata_DATA = mc.hlp

EXTRA_DIST = xnc.hlp
CLEANFILES = $(pkgdata_DATA)

mc.hlp: mc.1 $(srcdir)/xnc.hlp $(top_builddir)/src/man2hlp
	- $(top_builddir)/src/man2hlp mc.1 $(srcdir)/xnc.hlp mc.hlp
