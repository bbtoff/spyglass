# Picture credits / Crédits des images

The screenshots use photos from [Pexels](https://www.pexels.com) under the [Pexels licence](https://www.pexels.com/license/),
cropped, distorted, dulled and blurred to look like security cameras.

Les captures de la présentation utilisent des photos de [Pexels](https://www.pexels.com), sous la
[licence Pexels](https://www.pexels.com/license/) (utilisation et modification gratuites). Elles ont été recadrées,
déformées (grand angle), ternies, bruitées, passées en noir et blanc pour la vision de nuit, et les plaques
d'immatriculation ont été floutées.

| Caméra | Photo d'origine |
|---|---|
| Allee | https://www.pexels.com/photo/31353860/ |
| Rue | https://www.pexels.com/photo/19087253/ |
| Entree | https://www.pexels.com/photo/6937796/ |
| Jardin | https://www.pexels.com/photo/7546775/ |
| Terrasse | https://www.pexels.com/photo/7061662/ |
| Garage | https://www.pexels.com/photo/17181949/ |
| Atelier | https://www.pexels.com/photo/16243257/ |
| Parking | https://www.pexels.com/photo/16896042/ |

## Software included in the Docker image / Logiciels inclus dans l'image

Spyglass itself is under the [MIT licence](../LICENSE). The image also contains these components, each under its own licence:

| Component | Licence |
|---|---|
| [nginx](https://nginx.org) and njs | BSD-2-Clause |
| [hls.js](https://github.com/video-dev/hls.js) | Apache-2.0 |
| [OpenCV](https://opencv.org) | Apache-2.0 |
| [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) (faces) | MIT |
| [YOLOX](https://github.com/opencv/opencv_zoo/tree/main/models/object_detection_yolox) (people, vehicles) | Apache-2.0 |
| [PP-OCRv3](https://github.com/opencv/opencv_zoo/tree/main/models/text_detection_ppocr) (plates) | Apache-2.0 |
| [FFmpeg](https://ffmpeg.org) (Debian package) | GPL-2.0-or-later |
