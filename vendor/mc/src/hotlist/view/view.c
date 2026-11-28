/* Directory hotlist -- for the Midnight Commander
 * Copyright (C) 1994, 1995, 1996, 1997, 1998, 1999, 2000, 2001, 2002,
 * 2003, 2004, 2005, 2006, 2007,2008  Free Software Foundation, Inc.
 * 
 * 
 * See OrigAuthors.txt in top directory of module
 * 
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 2 of the License, or
 * (at your option) any later version.
 * 
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 * 
 * You should have received a copy of the GNU General Public License
 * along with this program; if not, write to the Free Software
 * Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301, USA.  
 */
/* ************************************************************************** */
#define USE_MC_MODULE__HOTLIST_PRIVATE_H 1
/* -------------------------------------------------------------------------- */
#include <config.h>

#include "global.h"
#include "tty.h"		/* COLS */
#include "color.h"		/* dialog_colors */
#include "dialog.h"

#include "hotlist/private.h"
#include "hotlist/library.h"
/* -------------------------------------------------------------------------- */
/* ************************************************************************** */
void hotlist_v_show_main_window(ts_hotlist *_hotlist){
//    Dlg_head *hotlist_dlg;
//    int hotlist_cols;

    // FIXME: init_i18n_stuff MUST be outsize of this module!..
//    hotlist_cols = init_i18n_stuff (_hotlist->state.type, COLS - 6);

/*    hotlist_dlg =
	create_dlg (0, 0, LINES - 2, hotlist_cols, dialog_colors,
		    hotlist_callback, help_node, title, DLG_CENTER | DLG_REVERSE);
*/
    

}
/* -------------------------------------------------------------------------- */
