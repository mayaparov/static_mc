/* (C) 1998 Red Hat Software, Inc. -- Licensing details are in the COPYING
   file accompanying popt source distributions, available from 
   ftp://ftp.redhat.com/pub/code/popt */

#ifdef HAVE_CONFIG_H
#include "config.h"
#endif

#include "poptalloca.h"
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "popt.h"
#include "poptint.h"

static int configLine(poptContext con, char * line) {
    int nameLength = strlen(con->appName);
    char * opt;
    struct poptAlias alias;
    char * entryType;
    char * longName = NULL;
    char shortName = '\0';

    if (strncmp(line, con->appName, nameLength)) return 0;
    line += nameLength;
    if (!*line || !isspace((unsigned char) *line)) return 0;
    while (*line && isspace((unsigned char) *line)) line++;
    if (!*line) return 0;
    entryType = line;

    while (*line && !isspace((unsigned char) *line)) line++;
    if (!*line) return 0;
    *line++ = '\0';
    while (*line && isspace((unsigned char) *line)) line++;
    if (!*line) return 0;
    opt = line;

    while (*line && !isspace((unsigned char) *line)) line++;
    if (!*line) return 0;
    *line++ = '\0';
    while (*line && isspace((unsigned char) *line)) line++;
    if (!*line) return 0;

    if (opt[0] == '-') {
        if (opt[1] == '-') {
            if (!opt[2]) return 0;
            longName = opt + 2;
        } else if (opt[1] && !opt[2]) {
            shortName = opt[1];
        } else {
            return 0;
        }
    } else {
        return 0;
    }

    if (!strcmp(entryType, "alias")) {
        int rc;
        rc = poptParseArgvString(line, &alias.argc, &alias.argv);
        if (rc) return rc;
        alias.longName = longName;
        alias.shortName = shortName;
        rc = poptAddAlias(con, alias, 0);
        if (rc) {
            free(alias.argv);
            return rc;
        }
    } else if (!strcmp(entryType, "exec")) {
        struct execEntry *execs;
        char *longNameCopy = NULL;
        char *scriptCopy;
        size_t execCount;

        if (con->numExecs < 0 || con->numExecs == INT_MAX ||
            (size_t) con->numExecs + 1 > (size_t) -1 / sizeof(*execs)) {
            errno = ENOMEM;
            return POPT_ERROR_ERRNO;
        }
        execCount = (size_t) con->numExecs + 1;
        if (longName) {
            errno = 0;
            longNameCopy = strdup(longName);
            if (longNameCopy == NULL) {
                if (errno == 0) errno = ENOMEM;
                return POPT_ERROR_ERRNO;
            }
        }
        errno = 0;
        scriptCopy = strdup(line);
        if (scriptCopy == NULL) {
            int savedErrno = errno;
            free(longNameCopy);
            errno = savedErrno ? savedErrno : ENOMEM;
            return POPT_ERROR_ERRNO;
        }

        errno = 0;
        execs = realloc(con->execs, sizeof(*execs) * execCount);
        if (execs == NULL) {
            int savedErrno = errno;
            free(longNameCopy);
            free(scriptCopy);
            errno = savedErrno ? savedErrno : ENOMEM;
            return POPT_ERROR_ERRNO;
        }

        con->execs = execs;
        con->execs[con->numExecs].longName = longNameCopy;
        con->execs[con->numExecs].shortName = shortName;
        con->execs[con->numExecs].script = scriptCopy;
        con->numExecs++;
    }
    return 0;
}

int poptReadConfigFile(poptContext con, const char * fn) {
    char readBuffer[4096];
    char fileLocal[4096];
    char * file = fileLocal;
    char localLine[128];
    char * line = localLine;
    size_t fileLength = 0, fileCapacity = sizeof(fileLocal);
    size_t lineLength, lineCapacity;
    int fd, rc, savedErrno, escaped, lineAllocated, fileAllocated;

    fd = open(fn, O_RDONLY);
    if (fd < 0) {
	if (errno == ENOENT)
	    return 0;
	else 
	    return POPT_ERROR_ERRNO;
    }

    fileAllocated = 0;

    for (;;) {
	ssize_t count;
	size_t amount;

	count = read(fd, readBuffer, sizeof(readBuffer));
	if (count < 0) {
	    if (errno == EINTR) continue;
	    savedErrno = errno ? errno : EIO;
	    (void) close(fd);
	    if (fileAllocated) free(file);
	    errno = savedErrno;
	    return POPT_ERROR_ERRNO;
	}
	if (count == 0) break;
	amount = (size_t) count;
	if (amount > (size_t) -1 - fileLength - 1) {
	    savedErrno = ENOMEM;
	    (void) close(fd);
	    if (fileAllocated) free(file);
	    errno = savedErrno;
	    return POPT_ERROR_ERRNO;
	}
	if (fileLength + amount + 1 > fileCapacity) {
	    size_t needed = fileLength + amount + 1;
	    size_t newCapacity = fileCapacity;
	    char * grown;

	    while (newCapacity < needed) {
		if (newCapacity > (size_t) -1 / 2) {
		    newCapacity = needed;
		    break;
		}
		newCapacity *= 2;
	    }
	    errno = 0;
	    if (fileAllocated)
		grown = realloc(file, newCapacity);
	    else
		grown = malloc(newCapacity);
	    if (grown == NULL) {
		savedErrno = errno ? errno : ENOMEM;
		(void) close(fd);
		if (fileAllocated) free(file);
		errno = savedErrno;
		return POPT_ERROR_ERRNO;
	    }
	    if (!fileAllocated) memcpy(grown, file, fileLength);
	    file = grown;
	    fileCapacity = newCapacity;
	    fileAllocated = 1;
	}
	memcpy(file + fileLength, readBuffer, amount);
	fileLength += amount;
    }

    /* Frozen 03k read the complete file and ignored close() failure before parsing. */
    (void) close(fd);
    file[fileLength] = '\0';

    lineCapacity = sizeof(localLine);
    lineAllocated = 0;
    lineLength = 0;
    escaped = 0;
    rc = 0;
    savedErrno = 0;

    {
	size_t i;
	for (i = 0; i < fileLength; i++) {
	    char ch = file[i];

	    if (escaped) {
		if (ch == '\n') {
		    lineLength--;
		    escaped = 0;
		    continue;
		}
		escaped = 0;
	    } else if (ch == '\\') {
		escaped = 1;
	    } else if (ch == '\n') {
		char * start;

		line[lineLength] = '\0';
		start = line;
		while (*start && isspace((unsigned char) *start)) start++;
		if (*start && *start != '#') {
		    rc = configLine(con, start);
		    if (rc) {
			savedErrno = errno;
			goto finished;
		    }
		}
		lineLength = 0;
		continue;
	    }

	    if (lineLength == lineCapacity - 1) {
		size_t newCapacity;
		char * grown;

		if (lineCapacity > (size_t) -1 / 2) {
		    errno = ENOMEM;
		    rc = POPT_ERROR_ERRNO;
		    savedErrno = errno;
		    goto finished;
		}
		newCapacity = lineCapacity * 2;
		if (lineAllocated) {
		    errno = 0;
		    grown = realloc(line, newCapacity);
		} else {
		    errno = 0;
		    grown = malloc(newCapacity);
		    if (grown != NULL) memcpy(grown, line, lineLength);
		}
		if (grown == NULL) {
		    rc = POPT_ERROR_ERRNO;
		    savedErrno = errno ? errno : ENOMEM;
		    goto finished;
		}
		line = grown;
		lineCapacity = newCapacity;
		lineAllocated = 1;
	    }
	    line[lineLength++] = ch;
	}
    }

finished:
    if (lineAllocated) free(line);
    if (fileAllocated) free(file);
    if (rc != 0) errno = savedErrno;
    return rc;
}

int poptReadDefaultConfig(poptContext con, int useEnv) {
    char *fn;
    const char* home;
    size_t homeLength;
    int rc;

    (void) useEnv;

    if (!con->appName) return 0;

    rc = poptReadConfigFile(con, "/etc/popt");
    if (rc) return rc;
    if (getuid() != geteuid()) return 0;

    if ((home = getenv("HOME"))) {
	homeLength = strlen(home);
	if (homeLength > (size_t) -1 - sizeof ("/.popt")) {
	    errno = ENOMEM;
	    return POPT_ERROR_ERRNO;
	}
	errno = 0;
	fn = malloc(homeLength + sizeof ("/.popt"));
	if (fn == NULL) {
	    if (errno == 0) errno = ENOMEM;
	    return POPT_ERROR_ERRNO;
	}
	strcpy(fn, home);
	strcat(fn, "/.popt");
	rc = poptReadConfigFile(con, fn);
	if (rc) {
	    int savedErrno = errno;
	    free(fn);
	    errno = savedErrno;
	    return rc;
	}
	free(fn);
    }

    return 0;
}

