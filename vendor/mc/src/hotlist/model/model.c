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

#include <stdlib.h>

#include "global.h" /* home_dir */

#include "hotlist/private.h"
/* -------------------------------------------------------------------------- */

ts_hotlist *Gf_default_hotlist = NULL;

/* ************************************************************************** */
void hotlist_m_loadall(ts_hotlist **_hotlist, int _vfs_or_hotlist){

    if (_hotlist == NULL) _hotlist = &Gf_default_hotlist;

    if (hotlist_m_is_needed_load(*_hotlist, NULL) == FALSE) return;

    hotlist_m_free(_hotlist);

    if ( ! hotlist_m_init(_hotlist)) {
	return;
    }

    if ( ! hotlist_m_load_from_file(*_hotlist, NULL)) {
	return;
    }
}
/* -------------------------------------------------------------------------- */
