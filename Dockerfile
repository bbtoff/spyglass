# Branche stable, avec ses correctifs de sécurité (l'image est aussi reconstruite chaque semaine)
FROM nginx:1.30

LABEL org.opencontainers.image.title="Spyglass for Frigate" \
      org.opencontainers.image.description="Alternative viewing interface for Frigate NVR" \
      net.unraid.docker.webui="http://[IP]:[PORT:80]/"

ARG VIGIE_VERSION=dev
ENV VIGIE_VERSION="${VIGIE_VERSION}" \
    FRIGATE_URL="" \
    VIGIE_TITLE="" \
    VIGIE_AUTH="on" \
    VIGIE_BLUR="on" \
    TRUSTED_PROXIES="10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"

# openssl : calcul des empreintes PBKDF2 par spyglass-passwd
# python3 + OpenCV + ffmpeg : floutage des visages et des plaques dans les exports
RUN apt-get update \
 && apt-get install -y --no-install-recommends openssl python3 python3-pip python3-cryptography ffmpeg ca-certificates \
 && pip3 install --no-cache-dir --break-system-packages "opencv-python-headless>=4.10,<5" "numpy<2.3" \
 && apt-get purge -y python3-pip && apt-get autoremove -y && rm -rf /var/lib/apt/lists/* /root/.cache \
 && sed -i '1i load_module modules/ngx_http_js_module.so;' /etc/nginx/nginx.conf \
 && rm -f /etc/nginx/conf.d/default.conf /usr/share/nginx/html/*

# Tout ce qui est téléchargé est vérifié par son empreinte : un fichier modifié à la source arrête la construction.
# Modèles de détection (OpenCV Model Zoo) : visages (YuNet), objets (YOLOX), texte (PP-OCRv3)
ADD --checksum=sha256:8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4 https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx /opt/vigie/models/
ADD --checksum=sha256:c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063 https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/object_detection_yolox/object_detection_yolox_2022nov.onnx /opt/vigie/models/
ADD --checksum=sha256:03f550c6b406fda8bf54bd8327815f6c7e2edd98cea02348c93d879254366587 https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/text_detection_ppocr/text_detection_en_ppocrv3_2023may.onnx /opt/vigie/models/
COPY blur/ /opt/vigie/blur/
COPY 41-vigie-blur.sh /docker-entrypoint.d/41-vigie-blur.sh
# Service local : dispositions, notifications (Web Push), maison, caméras motorisées, sauvegarde
COPY svc/ /opt/vigie/svc/
COPY 42-vigie-svc.sh /docker-entrypoint.d/42-vigie-svc.sh

COPY default.conf.in auth.js headers.conf.in /etc/vigie/
COPY 40-vigie.sh /docker-entrypoint.d/40-vigie.sh
COPY vigie-passwd /usr/local/bin/vigie-passwd
# même outil sous son nouveau nom
RUN ln -s vigie-passwd /usr/local/bin/spyglass-passwd
COPY html/ /usr/share/nginx/html/
# Pages anglaises, générées depuis les françaises : la construction échoue s'il manque une traduction
COPY i18n/ /tmp/i18n/
RUN python3 /tmp/i18n/build.py /usr/share/nginx/html && rm -rf /tmp/i18n
# Lecteur HLS pour les enregistrements et les événements
ADD --checksum=sha256:99a4302fc2142d36c221ab34a88a0804efe1f4670b4420da8e2a712f4f77d85a https://cdn.jsdelivr.net/npm/hls.js@1.7.5/dist/hls.min.js /usr/share/nginx/html/hls.min.js
RUN chmod 755 /docker-entrypoint.d/40-vigie.sh /docker-entrypoint.d/41-vigie-blur.sh /docker-entrypoint.d/42-vigie-svc.sh /usr/local/bin/vigie-passwd \
 && chmod 644 /opt/vigie/models/* /opt/vigie/blur/* /opt/vigie/svc/* \
 && python3 -c "import cryptography; print('cryptography', cryptography.__version__)" \
 && python3 -c "import cv2, numpy; assert hasattr(cv2, 'FaceDetectorYN'); print('OpenCV', cv2.__version__)" \
 && chmod 644 /etc/vigie/* /usr/share/nginx/html/hls.min.js \
 && touch /usr/share/nginx/html/config.js

VOLUME /config
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1/healthz', timeout=4)" || exit 1
