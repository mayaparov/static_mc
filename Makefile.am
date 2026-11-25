## Process this file with automake to create Makefile.in.

AUTOMAKE_OPTIONS = 1.5

SUBDIRS = intl po m4 vfs slang edit src lib doc syntax

EXTRA_DIST = FAQ HACKING INSTALL.FAST MAINTAINERS README.QNX TODO pkginfo.in prototype.in mc.qpg mc.spec \
 locale/mc_messages/LC_MESSAGES/SYS_LC_MESSAGES

noinst_DATA = mc.spec mc.qpg pkginfo prototype
dist_noinst_SCRIPTS = build-glib1.sh build-glib2.sh

ACLOCAL_AMFLAGS = -I m4


install-data-hook:
	$(MKDIR_P) "$(DESTDIR)$(pkgdatadir)/locale/mc_messages/LC_MESSAGES"
	$(INSTALL_DATA) "$(srcdir)/locale/mc_messages/LC_MESSAGES/SYS_LC_MESSAGES" "$(DESTDIR)$(pkgdatadir)/locale/mc_messages/LC_MESSAGES/SYS_LC_MESSAGES"

uninstall-hook:
	rm -f "$(DESTDIR)$(pkgdatadir)/locale/mc_messages/LC_MESSAGES/SYS_LC_MESSAGES"
