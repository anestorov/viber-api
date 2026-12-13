# Viber Desktop is x86_64-only (compose builds linux/amd64; Apple Silicon runs it emulated).
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    DISPLAY=:99 \
    QTWEBENGINE_DISABLE_SANDBOX=1 \
    QTWEBENGINE_CHROMIUM_FLAGS=--no-sandbox \
    LANG=C.UTF-8

RUN apt-get update && apt-get install -y --no-install-recommends \
      xvfb x11vnc openbox xdotool xclip imagemagick dbus-x11 supervisor \
      novnc websockify python3 python3-venv wget ca-certificates fonts-noto-color-emoji \
      libxcb-xinerama0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
      libxcb-render-util0 libxcb-xkb1 libxkbcommon-x11-0 libxcb-cursor0 libnss3 libasound2t64 \
 && wget -q -O /tmp/viber.deb https://download.cdn.viber.com/cdn/desktop/Linux/viber.deb \
 && apt-get install -y /tmp/viber.deb \
 && rm -rf /tmp/viber.deb /var/lib/apt/lists/*

RUN useradd -m -s /bin/bash viber
WORKDIR /opt/viber-api
COPY requirements.txt .
RUN python3 -m venv venv && venv/bin/pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY docker/supervisord.conf /etc/supervisor/conf.d/viber.conf
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# Viber's login/session data - mount a volume here
VOLUME /home/viber/.ViberPC
EXPOSE 8000 5900 6080
ENTRYPOINT ["/entrypoint.sh"]
