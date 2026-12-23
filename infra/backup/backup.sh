#!/bin/sh
# Copia de seguridad de Zonda: la base de datos (pg_dump) y las fotos y firmas de las entregas.
# Corre una vez por día y borra las copias de más de BACKUP_KEEP_DAYS días.
#   backup.sh         -> queda corriendo y hace una copia por día (la primera al arrancar)
#   backup.sh ahora   -> hace una copia y termina
set -eu

KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
DEST=/backups

copy() {
  stamp="$(date +%Y-%m-%d_%H%M)"
  pg_dump --format=custom --file="$DEST/zonda-$stamp.dump.tmp"
  mv "$DEST/zonda-$stamp.dump.tmp" "$DEST/zonda-$stamp.dump"
  tar -czf "$DEST/fotos-$stamp.tar.gz.tmp" -C /media .
  mv "$DEST/fotos-$stamp.tar.gz.tmp" "$DEST/fotos-$stamp.tar.gz"
  find "$DEST" -name 'zonda-*.dump' -mtime +"$KEEP_DAYS" -delete
  find "$DEST" -name 'fotos-*.tar.gz' -mtime +"$KEEP_DAYS" -delete
  echo "$(date -Iseconds) copia lista: zonda-$stamp.dump y fotos-$stamp.tar.gz"
}

if [ "${1:-}" = "ahora" ]; then
  copy
  exit 0
fi

while true; do
  copy || echo "$(date -Iseconds) la copia falló; se reintenta en una hora" >&2
  sleep 86400
done
