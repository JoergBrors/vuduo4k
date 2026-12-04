SUMMARY = "Enigma2 sender catalogue and bouquet manager with backup and rollback"
HOMEPAGE = "https://github.com/JoergBrors/vuduo4k"
# The repository has no license yet; the owner has to choose one before distribution.
LICENSE = "LicenseRef-smartbouquetmanager-CLOSED"
NO_GENERIC_LICENSE[smartbouquetmanager-CLOSED] = "SmartBouquetManager/packaging/LICENSE.CLOSED"
LIC_FILES_CHKSUM = "file://SmartBouquetManager/packaging/LICENSE.CLOSED;md5=a3fdf2a68b7fabd7a12c664e7b6717e4"

PV = "0.2.0"
PR = "r0"
SRCREV = "3f6b20d629c96428a2b3a06a2cdec5bd3e5df59d"
SRC_URI = "git://github.com/JoergBrors/vuduo4k.git;protocol=https;nobranch=1"

# Pure Python and shell: one package for all architectures.
inherit allarch update-rc.d
INHIBIT_DEFAULT_DEPS = "1"

INITSCRIPT_NAME = "smartbouquetmanager"
INITSCRIPT_PARAMS = "defaults 90 10"

# Verified against the OpenATV 8.0.1 duo4k rootfs (Emulator/rootfs_deps.py).
RDEPENDS:${PN} = "\
    ca-certificates \
    python3-compression \
    python3-core \
    python3-crypt \
    python3-difflib \
    python3-email \
    python3-html \
    python3-io \
    python3-json \
    python3-math \
    python3-mime \
    python3-misc \
    python3-netclient \
    python3-netserver \
    python3-stringold \
    python3-unixadmin \
    python3-xml \
"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

SBM = "${S}/SmartBouquetManager"

do_install() {
    install -d ${D}/opt/smartbouquetmanager/sbm/static
    install -m 0644 ${SBM}/app.py ${SBM}/astra.py ${D}/opt/smartbouquetmanager/
    install -m 0644 ${SBM}/sbm/*.py ${D}/opt/smartbouquetmanager/sbm/
    install -m 0644 ${SBM}/sbm/static/* ${D}/opt/smartbouquetmanager/sbm/static/
    install -d ${D}${sysconfdir}/init.d ${D}${sysconfdir}/default ${D}${bindir}
    install -m 0755 ${SBM}/packaging/files/init ${D}${sysconfdir}/init.d/smartbouquetmanager
    install -m 0644 ${SBM}/packaging/files/default ${D}${sysconfdir}/default/smartbouquetmanager
    install -m 0755 ${SBM}/packaging/files/launcher ${D}${bindir}/smartbouquetmanager
}

FILES:${PN} = "/opt/smartbouquetmanager ${sysconfdir} ${bindir}"
CONFFILES:${PN} = "${sysconfdir}/default/smartbouquetmanager"

# update-rc.d.bbclass adds the rc links and stop/remove handling.
pkg_postinst:${PN}:append() {
    if [ -z "$D" ]; then
        install -d -m 0700 /etc/smartbouquetmanager
    fi
}
