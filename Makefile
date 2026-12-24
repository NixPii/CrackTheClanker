# Build and install CrackTheClanker from source, on Linux:
#   make && make check && sudo make install
# Settings: PREFIX (default /usr/local), DESTDIR, PYTHON (what whip will run with).

VERSION := $(shell sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)
PREFIX  ?= /usr/local
PYTHON  ?= $(shell command -v python3)
# Runs during the build. Differs from PYTHON only when packaging for another system.
PYTHON_CHECK ?= $(PYTHON)
LIBDIR   = $(PREFIX)/lib/whip
BINDIR   = $(PREFIX)/bin
DATADIR  = $(PREFIX)/share
NAME     = cracktheclanker-$(VERSION)
SOURCES  = LICENSE Makefile README.md flake.lock flake.nix packaging pyproject.toml tests whip

all: build/whip

# Rewritten every time, because PREFIX and PYTHON may have changed.
build/whip: FORCE
	@mkdir -p build/pycheck
	$(PYTHON_CHECK) -c 'import sys; assert sys.version_info >= (3, 9), "whip needs Python 3.9 or later"'
	PYTHONPYCACHEPREFIX=build/pycheck $(PYTHON_CHECK) -m compileall -q whip
	sed -e 's|@PYTHON@|$(PYTHON)|' -e 's|@LIBDIR@|$(LIBDIR)|' packaging/launcher.in > $@
	chmod 755 $@

check:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m unittest discover -s tests -t .

# Installs what "make" built, so give both the same PREFIX.
install:
	@test -f build/whip || { echo 'Run "make" first'; exit 1; }
	@grep -q '"$(LIBDIR)"' build/whip || { echo 'Run "make PREFIX=$(PREFIX)" first'; exit 1; }
	rm -rf "$(DESTDIR)$(LIBDIR)"
	install -d "$(DESTDIR)$(LIBDIR)/whip"
	install -m 644 whip/*.py "$(DESTDIR)$(LIBDIR)/whip/"
	install -D -m 755 build/whip "$(DESTDIR)$(BINDIR)/whip"
	ln -sf whip "$(DESTDIR)$(BINDIR)/cracktheclanker"
	install -D -m 644 packaging/whip.desktop "$(DESTDIR)$(DATADIR)/applications/whip.desktop"
	install -D -m 644 packaging/whip.svg "$(DESTDIR)$(DATADIR)/icons/hicolor/scalable/apps/whip.svg"
	install -D -m 644 LICENSE "$(DESTDIR)$(DATADIR)/licenses/cracktheclanker/LICENSE"

uninstall:
	rm -rf "$(DESTDIR)$(LIBDIR)" "$(DESTDIR)$(DATADIR)/licenses/cracktheclanker"
	rm -f "$(DESTDIR)$(BINDIR)/whip" "$(DESTDIR)$(BINDIR)/cracktheclanker" "$(DESTDIR)$(DATADIR)/applications/whip.desktop"
	rm -f "$(DESTDIR)$(DATADIR)/icons/hicolor/scalable/apps/whip.svg"

# The source archive, which the Gentoo ebuild builds from.
dist:
	@mkdir -p dist
	tar --transform 's|^|$(NAME)/|' --exclude=__pycache__ --exclude=Manifest --sort=name \
	    --owner=0 --group=0 --numeric-owner -czf dist/$(NAME).tar.gz $(SOURCES)

# Every binary package; see the script for what it needs.
packages:
	packaging/build.sh

clean:
	rm -rf build dist

FORCE:
.PHONY: all check install uninstall dist packages clean FORCE
