# Voice Studio Light

Light es una variante de distribución del mismo código Electron. Incluye la interfaz, el puente Python base y FFmpeg. Los motores locales se descargan desde **Configuración → Motores locales opcionales**:

| Paquete | Contenido |
| --- | --- |
| Qwen | Entorno Qwen y modelo Qwen3 Base exportado para OpenVINO CPU |
| Melo/OpenVoice | Entorno MeloTTS y checkpoints de OpenVoice V2 |
| STT local | Whisper.cpp, faster-whisper y modelos de transcripción |

## Construcción

Parte de un portable completo probado que contenga esos componentes. Desde este repositorio:

```powershell
.\BUILD_LIGHT_PORTABLE.ps1 -FullPortable 'C:\ruta\Voice_Studio_by_LQTAC'
```

El script crea una carpeta Light y otra con los ZIP descargables, `component_manifest.json` y `SHA256SUMS_LIGHT.json`. Se puede indicar `-OutputRoot`, `-PacksRoot` y `-BaseUrl` para otro destino o alojamiento HTTPS. `-SkipPacks` genera solo la carpeta Light para una comprobación rápida; esa carpeta no ofrece descargas hasta incorporar el manifiesto y los paquetes.

El constructor omite las muestras y perfiles personales, proyectos, audios generados y entornos/modelos opcionales. El ZIP Light vuelve a sustituir `voice_profiles.json` por `{}` como protección adicional. Comprueba el contenido antes de distribuirlo.

## Publicación

Publica **todos** los ZIP de la carpeta de paquetes en la Release cuyo tag coincida con la versión de `package.json`. El `BaseUrl` usado al construir debe señalar a esos archivos. Cada ZIP se limita a menos de 2 GiB para GitHub Releases. El manifiesto incorporado en Light fija el tamaño y SHA-256 de cada archivo; si una descarga no coincide, se rechaza.

`PUBLISH_LIGHT.ps1 -PacksRoot 'C:\ruta\Voice_Studio_by_LQTAC_Packs_vX.Y.Z'` comprueba hashes y prepara un **borrador** de Release con todos los archivos. Añade `-Publish` únicamente cuando el código de esa versión ya esté en `main` y se haya probado el ZIP descargado.

La aplicación instala cada componente en la carpeta portable, sin tocar las muestras ni los proyectos. Para actualizar motores o cambiar de alojamiento, genera una nueva versión de Light y un manifiesto nuevo. Mantén la distribución completa como alternativa para quienes necesitan trabajar sin Internet.
