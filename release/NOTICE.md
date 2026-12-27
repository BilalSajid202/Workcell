# Distribution inventory

Workcell 1.0.0 is distributed under the [MIT License](../LICENSE). The same license accompanies the installed wheel under its dist-info/licenses directory. The offline CLI ZIP includes Workcell source and local adapters. The CLI wheel has no third-party Python dependencies.

The operator supplies the host CPython, pip, Git, Linux and Docker installation. Keep the installation's notices and applicable vendor terms.

The separate Linux backend archive contains third-party software under its own licenses. The Workcell MIT license covers only Workcell's contributions. Within the image see /usr/share/doc/workcell/base-packages.json, /usr/share/doc/*/copyright, /usr/share/common-licenses, /usr/local/lib/python3.12/LICENSE.txt and /opt/cell/*.dist-info for package versions, copyright and license files. The runtime uses system libpq with pure Python Psycopg. The build inputs in integration/SHA256SUMS include tools and wheels excluded from the shipped filesystem.

The companion library source ZIP contains matching Debian source package descriptors, upstream archives and Debian patches for selected runtime libraries, plus the Psycopg source distribution. Its debian.json lists base package versions. Use dpkg-source -x on a descriptor with its adjacent archives to unpack a Debian source tree. Keep the source ZIP and notices alongside the image when handing off the release. The runtime assembly code is in integration/runtime_fs.py.
