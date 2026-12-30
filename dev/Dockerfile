FROM ubuntu:26.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        sway foot grim xwayland dbus procps curl ca-certificates gnupg \
        python3 python3-gi gir1.2-gtk-4.0 python3-tldextract \
        fonts-dejavu-core libgl1-mesa-dri \
 && rm -rf /var/lib/apt/lists/*

RUN curl -fsSLo /usr/share/keyrings/brave-browser-archive-keyring.gpg \
        https://brave-browser-apt-release.s3.brave.com/brave-browser-archive-keyring.gpg \
 && echo "deb [signed-by=/usr/share/keyrings/brave-browser-archive-keyring.gpg] https://brave-browser-apt-release.s3.brave.com/ stable main" \
        > /etc/apt/sources.list.d/brave-browser-release.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends brave-browser \
 && rm -rf /var/lib/apt/lists/*

RUN userdel -r ubuntu 2>/dev/null || true \
 && useradd --create-home --uid 1000 --shell /bin/bash tv \
 && mkdir -p /etc/tv-nook /usr/lib/tv-nook /usr/share/tv-nook /var/lib/tv-nook/icons \
 && chown -R tv:tv /etc/tv-nook /usr/lib/tv-nook /usr/share/tv-nook /var/lib/tv-nook

USER tv
WORKDIR /home/tv
ENV PYTHONPATH=/src/launcher \
    PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["bash", "/src/dev/check.sh"]
