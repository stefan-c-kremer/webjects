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
echo 'Install the Helpdesk cookie disclosure.'
echo 'The update changes only the course HTML, JavaScript and CSS and briefly restarts Webjects. Enter credentials only here.'
(cd ../dist && shasum -a 256 -c Webjects-Server.sha256)
log=$(mktemp /tmp/webjects-cookies-status.XXXXXXXX)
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
stage="building the cookie disclosure"
echo "$stage" >> "$log"
old=sha256:2a018290c206a288baa2ef87d3aa95905abd4020a4ef28615e320a46e9e0081b
base=webjects-course:redirect-10c9992179ad
[[ $(helpdesk_ssh "${opts[@]}" helpdesk "docker image inspect --format '{{.Id}}' $base") == "$old" ]]
tag=webjects-course:cookies-$(cut -c1-12 ../dist/Webjects-Server.sha256)
build_cookies() (
tmp=$(mktemp -d)
trap 'for file in "$tmp/course.html" "$tmp/course.js" "$tmp/course.css" "$tmp/Dockerfile"; do if [[ -f $file ]]; then unlink "$file"; fi; done; rmdir "$tmp"' EXIT
for file in course.html course.js course.css; do
    unzip -p ../dist/Webjects-Server.zip "Webjects-Server/webjects/$file" > "$tmp/$file"
    chmod 644 "$tmp/$file"
done
grep -F 'How Helpdesk uses cookies' "$tmp/course.js" >/dev/null
printf 'FROM %s\nCOPY course.html course.js course.css /opt/Webjects-Server/webjects/\n' "$base" > "$tmp/Dockerfile"
COPYFILE_DISABLE=1 tar -cf - -C "$tmp" Dockerfile course.html course.js course.css | helpdesk_ssh -T "${opts[@]}" helpdesk "set -- '$tag'; $(cat docker-build.sh)"
)
build_cookies
image=$(helpdesk_ssh "${opts[@]}" helpdesk "docker image inspect --format '{{.Id}}' $tag")
[[ $image =~ ^sha256:[0-9a-f]{64}$ ]]
stage="activating the cookies update"
echo "$stage" >> "$log"
echo "Enter your sudo password when prompted."
payload=$(base64 < update-welcome.sh | tr -d '\n')
unit=webjects-cookies-$(date +%s)
helpdesk_ssh -t "${opts[@]}" helpdesk "sudo systemd-run --wait --collect --unit=$unit /bin/bash -c 'set -o pipefail; echo $payload | base64 -d | /bin/bash -s -- $image cookies'; rc=\$?; exit \$rc" || {
    helpdesk_ssh -t "${opts[@]}" helpdesk "sudo journalctl --no-pager -u $unit -n 16"
    exit 1
}
echo "Service updated" >> "$log"
curl -fsS --max-time 10 https://helpdesk.socs.uoguelph.ca/ | grep -F '<template id="welcome">' >/dev/null
echo "Verified HTTPS. The Helpdesk cookie disclosure is installed."
