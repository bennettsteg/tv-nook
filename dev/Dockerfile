# A throwaway Linux machine to try config/sway.conf and the Launcher on a development PC.
# Built and run by dev/sway-test.sh; nothing in here is part of the package.
#
# It has what the package depends on (Sway, foot, GTK 4 for the Launcher, Brave) but no systemd,
# no seatd and no real screen: Sway runs headless and grim takes the screenshots. The repo itself
# is NOT copied in. dev/sway-test.sh mounts it at /src, so editing config/sway.conf, the Launcher
# or dev/check.sh needs no rebuild; only a change to this file does.

# The release the package targets, so Sway behaves as it does on the real machine.
FROM ubuntu:26.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        sway foot grim xwayland dbus procps curl ca-certificates gnupg \
        python3 python3-gi gir1.2-gtk-4.0 python3-tldextract \
        fonts-dejavu-core libgl1-mesa-dri \
 && rm -rf /var/lib/apt/lists/*

# Brave from its own apt repository, the same one install.sh adds on a real machine.
RUN curl -fsSLo /usr/share/keyrings/brave-browser-archive-keyring.gpg \
        https://brave-browser-apt-release.s3.brave.com/brave-browser-archive-keyring.gpg \
 && echo "deb [signed-by=/usr/share/keyrings/brave-browser-archive-keyring.gpg] https://brave-browser-apt-release.s3.brave.com/ stable main" \
        > /etc/apt/sources.list.d/brave-browser-release.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends brave-browser \
 && rm -rf /var/lib/apt/lists/*

# The same `tv` user as the package. The folders the package installs into belong to it here, so the
# run script can put the repo's files where the config expects them (/usr/lib/tv-nook and so on).
RUN userdel -r ubuntu 2>/dev/null || true \
 && useradd --create-home --uid 1000 --shell /bin/bash tv \
 && mkdir -p /etc/tv-nook /usr/lib/tv-nook /usr/share/tv-nook /var/lib/tv-nook/icons \
 && chown -R tv:tv /etc/tv-nook /usr/lib/tv-nook /usr/share/tv-nook /var/lib/tv-nook

USER tv
WORKDIR /home/tv
ENV PYTHONPATH=/src/launcher \
    PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["bash", "/src/dev/check.sh"]
