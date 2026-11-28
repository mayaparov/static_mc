/* (C) 1998 Red Hat Software, Inc. -- Licensing details are in the COPYING
   file accompanying popt source distributions, available from 
   ftp://ftp.redhat.com/pub/code/popt */

#ifdef HAVE_CONFIG_H
#include "config.h"
#endif

#include "poptalloca.h"
#include <ctype.h>
#include <errno.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>

#include "popt.h"

#define POPT_ARGV_ARRAY_GROW_DELTA 5

int poptParseArgvString(const char * s, int * argcPtr, char *** argvPtr) {
    char * buf, * bufStart, * dst;
    const char * src;
    char quote = '\0';
    int argvAlloced = POPT_ARGV_ARRAY_GROW_DELTA;
    char ** argv;
    char ** argv2;
    int argc = 0;
    int i;
    size_t inputLen, buflen, packedSize, vectorSize;

    errno = 0;
    argv = malloc(sizeof(*argv) * (size_t) argvAlloced);
    if (argv == NULL) {
	if (errno == 0)
	    errno = ENOMEM;
        return POPT_ERROR_ERRNO;
    }
    inputLen = strlen(s);
    if (inputLen == (size_t) -1) {
	free(argv);
	errno = ENOMEM;
	return POPT_ERROR_ERRNO;
    }
    buflen = inputLen + 1;
    bufStart = buf = alloca(buflen);
    memset(buf, '\0', buflen);

    src = s;
    argv[argc] = buf;

    while (*src) {
	if (quote == *src) {
	    quote = '\0';
	} else if (quote) {
	    if (*src == '\\') {
		src++;
		if (!*src) {
		    free(argv);
		    return POPT_ERROR_BADQUOTE;
		}
		if (*src != quote) *buf++ = '\\';
	    }
	    *buf++ = *src;
	} else if (isspace((unsigned char) *src)) {
	    if (*argv[argc]) {
		if (argc == INT_MAX) {
		    free(argv);
		    errno = ENOMEM;
		    return POPT_ERROR_ERRNO;
		}
		buf++, argc++;
		if (argc == argvAlloced) {
		    char ** argvNew;
		    if (argvAlloced > INT_MAX - POPT_ARGV_ARRAY_GROW_DELTA ||
			(size_t) (argvAlloced + POPT_ARGV_ARRAY_GROW_DELTA) >
			    (size_t) -1 / sizeof(*argv)) {
			free(argv);
			errno = ENOMEM;
			return POPT_ERROR_ERRNO;
		    }
		    argvAlloced += POPT_ARGV_ARRAY_GROW_DELTA;
		    errno = 0;
		    argvNew = realloc(argv, sizeof(*argv) * (size_t) argvAlloced);
		    if (argvNew == NULL) {
			int savedErrno = errno;
			free(argv);
			errno = savedErrno ? savedErrno : ENOMEM;
			return POPT_ERROR_ERRNO;
		    }
		    argv = argvNew;
		}
		argv[argc] = buf;
	    }
	} else switch (*src) {
	  case '"':
	  case '\'':
	    quote = *src;
	    break;
	  case '\\':
	    src++;
	    if (!*src) {
		free(argv);
		return POPT_ERROR_BADQUOTE;
	    }
	    /* fallthrough */
	  default:
	    *buf++ = *src;
	}

	src++;
    }

    if (*argv[argc]) {
	if (argc == INT_MAX) {
	    free(argv);
	    errno = ENOMEM;
	    return POPT_ERROR_ERRNO;
	}
	argc++, buf++;
    }

    if ((size_t) argc > (size_t) -1 / sizeof(*argv)) {
	free(argv);
	errno = ENOMEM;
	return POPT_ERROR_ERRNO;
    }
    vectorSize = (size_t) argc * sizeof(*argv);
    packedSize = (size_t) (buf - bufStart);
    if (packedSize > (size_t) -1 - vectorSize) {
	free(argv);
	errno = ENOMEM;
	return POPT_ERROR_ERRNO;
    }
    packedSize += vectorSize;
    if (packedSize == 0)
	packedSize = 1;
    errno = 0;
    dst = malloc(packedSize);
    if (dst == NULL) {
	int savedErrno = errno;
	free(argv);
	errno = savedErrno ? savedErrno : ENOMEM;
	return POPT_ERROR_ERRNO;
    }
    argv2 = (void *) dst;
    dst += vectorSize;
    if (vectorSize != 0)
	memcpy(argv2, argv, vectorSize);
    if ((size_t) (buf - bufStart) != 0)
	memcpy(dst, bufStart, (size_t) (buf - bufStart));

    for (i = 0; i < argc; i++) {
	argv2[i] = dst + (argv[i] - bufStart);
    }

    free(argv);

    *argvPtr = argv2;
    *argcPtr = argc;

    return 0;
}
