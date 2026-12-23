#!/bin/bash
# Run cleanup in the child before pausing, including after an error or Ctrl-C.
if [ -t 0 ] && [ "${WEBJECTS_LAUNCH_CHILD:-}" != 1 ]; then
    trap ':' INT
    code=0
    WEBJECTS_LAUNCH_CHILD=1 /bin/bash "$0" "$@" || code=$?
    if [ "$code" -eq 0 ]; then
        printf '\nFinished. '
    else
        printf '\nStopped with exit status %s. Review the messages above. ' "$code"
    fi
    printf 'Press Return to close this window. '
    IFS= read -r answer || :
    exit "$code"
fi
set -Eeuo pipefail
stage="checking the release"
trap 'printf "Installer failed while %s (line %s).\n" "$stage" "$LINENO" >&2' ERR
cd "$(dirname "$0")"
source ./helpdesk-ssh.sh
echo 'Redirect signed-out Developer Mode visits to Helpdesk sign-in.'
echo 'The update changes the request handler and HTTPS restart behavior and briefly restarts Webjects. Enter credentials only here.'
(cd ../dist && shasum -a 256 -c Webjects-Server.sha256)
log=$(mktemp /tmp/webjects-redirect-status.XXXXXXXX)
echo "Deployment progress saved in $log"
trap 'printf "Stopped during %s on line %s.\n" "$stage" "$LINENO" | tee -a "$log" >&2' ERR
stage="connecting to Helpdesk"
d="$HOME/.ssh/webjects-deploy"
mkdir -p -m 700 "$d"
[[ -O $d && ! -L $d ]]
opts=(-o StrictHostKeyChecking=yes -S "$d/link")
if ! ssh "${opts[@]}" -O check helpdesk 2>/dev/null; then
    opts=(-o StrictHostKeyChecking=yes -S "$d/install-$$")
    ssh "${opts[@]}" -o ServerAliveInterval=30 -fMN helpdesk
    trap 'ssh "${opts[@]}" -O exit helpdesk || :' EXIT
fi
opts+=(-o BatchMode=yes)
[[ $(helpdesk_ssh "${opts[@]}" helpdesk 'hostname -f') == helpdesk.socs.uoguelph.ca ]]
stage="building the sign-in redirect"
echo "$stage" >> "$log"
old=sha256:ddaab25714c2d0a56360631c4ee3f8f9e602c8919ecbeea7c3735ec6a15e7b53
base=webjects-course:toolbar-3da47b10c992
[[ $(helpdesk_ssh "${opts[@]}" helpdesk "docker image inspect --format '{{.Id}}' $base") == "$old" ]]
tag=webjects-course:redirect-$(cut -c1-12 ../dist/Webjects-Server.sha256)
build_redirect() (
tmp=$(mktemp -d)
trap 'for file in "$tmp/transport.py" "$tmp/course.py" "$tmp/Dockerfile"; do if [[ -f $file ]]; then unlink "$file"; fi; done; rmdir "$tmp"' EXIT
unzip -p ../dist/Webjects-Server.zip Webjects-Server/webjects/course.py > "$tmp/course.py"
grep -F '303 See Other' "$tmp/course.py" >/dev/null
unzip -p ../dist/Webjects-Server.zip Webjects-Server/webjects/transport.py > "$tmp/transport.py"
chmod 644 "$tmp/course.py" "$tmp/transport.py"
printf 'FROM %s\nCOPY course.py transport.py /opt/Webjects-Server/webjects/\n' "$base" > "$tmp/Dockerfile"
COPYFILE_DISABLE=1 tar -cf - -C "$tmp" Dockerfile course.py transport.py | helpdesk_ssh -T "${opts[@]}" helpdesk "set -- '$tag'; $(cat docker-build.sh)"
)
build_redirect
image=$(helpdesk_ssh "${opts[@]}" helpdesk "docker image inspect --format '{{.Id}}' $tag")
[[ $image =~ ^sha256:[0-9a-f]{64}$ ]]
stage="activating the redirect update"
echo "$stage" >> "$log"
echo "Enter your sudo password when prompted."
payload=$(base64 < update-welcome.sh | tr -d '\n')
unit=webjects-redirect-$(date +%s)
helpdesk_ssh -t "${opts[@]}" helpdesk "sudo systemd-run --wait --collect --unit=$unit /bin/bash -c 'set -o pipefail; echo $payload | base64 -d | /bin/bash -s -- $image redirect'; rc=\$?; exit \$rc" || {
    helpdesk_ssh -t "${opts[@]}" helpdesk "sudo journalctl --no-pager -u $unit -n 16"
    exit 1
}
echo "Service updated" >> "$log"
curl -fsS --max-time 10 https://helpdesk.socs.uoguelph.ca/ | grep -F '<template id="welcome">' >/dev/null
echo "Verified HTTPS. Signed-out Developer Mode visits now open the sign-in page."
