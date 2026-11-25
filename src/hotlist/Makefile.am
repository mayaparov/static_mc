AM_CFLAGS = -I../ $(GLIB_CFLAGS)

noinst_LIBRARIES = libmchotlist.a

libmchotlist_a_SOURCES = \
	public.h				\
	private.h				\
	\
	model/model.c				\
	model/model_hotlist.c			\
	model/model_hotlist_element.c		\
	\
	view/view.c				\
	view/view_main_window.c			\
	view/view_main_window_callback.c	\
	\
	controller/controller.c			\
	\
	library/library.c'			\
	library.h

EXTRA_DIST = OrigAuthors.txt
