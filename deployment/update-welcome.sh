#!/bin/bash
# Run as a transient system service. A lost SSH terminal must not stop the switch.
set -Eeuo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
host=helpdesk.socs.uoguelph.ca
[[ $EUID == 0 && $(hostname -f) == "$host" ]]
exec 9>/run/webjects-switch.lock
flock -n 9
image=$1
[[ $image =~ ^sha256:[0-9a-f]{64}$ ]]
docker image inspect "$image" >/dev/null
worker=webjects-desktop-skremer
site=webjects-course
base=/etc/systemd/system
course=$base/$site.service.d/50-developer.conf
desktop=$base/$worker.service
old=$(docker inspect -f '{{.Image}}' "$site")
mode=${2:-install}
if [[ $mode == requests ]]; then
    [[ $old == $(docker image inspect -f '{{.Id}}' webjects-course:discussions-3c0cb308846f) ]]
elif [[ $mode == discussions ]]; then
    [[ $old == $(docker image inspect -f '{{.Id}}' webjects-course:administration-56631d043800) ]]
elif [[ $mode == administration ]]; then
    [[ $old == $(docker image inspect -f '{{.Id}}' webjects-course:content-5a22f1acce02) ]]
elif [[ $mode == content ]]; then
    [[ $old == $(docker image inspect -f '{{.Id}}' webjects-course:cookies-f76ac3f8f17e) ]]
elif [[ $mode == cookies ]]; then
    [[ $old == sha256:2a018290c206a288baa2ef87d3aa95905abd4020a4ef28615e320a46e9e0081b ]]
elif [[ $mode == redirect ]]; then
    [[ $old == sha256:ddaab25714c2d0a56360631c4ee3f8f9e602c8919ecbeea7c3735ec6a15e7b53 ]]
elif [[ $mode == toolbar ]]; then
    [[ $old == sha256:e36e1fb25717c0d29715a9601d402e302010a15be7ca1e195982322671d81fde ]]
else
    [[ $mode == install ]]
    [[ $old == sha256:2977fcd8973bbb8d9732b33e896281efa9f1f6aaef587fbc338a494e3a6236a0 ]]
fi
[[ $(docker inspect -f '{{.Image}}' "$worker") == "$old" ]]
grep -Fq "$old /data/course.db --workspaces /bridge" "$course"
grep -Fq "$old -B -m webjects.desktop_worker" "$desktop"
data=/srv/webjects/course
workspace=/srv/webjects/workspaces/skremer
[[ -f "$data/course.db" && -f "$workspace/image/desktop.db" ]]
[[ ! -L /srv/webjects && ! -L /srv/webjects/backups ]]
[[ $(stat -c %u:%a /srv/webjects) =~ ^0:7[015][015]$ ]]
install -d -o root -g root -m 0700 /srv/webjects/backups
saved=$(mktemp -d /srv/webjects/backups/webjects-welcome.XXXXXXXX)
echo "Backup in $saved"
cp -a "$course" "$desktop" "$saved/"
wait_for_port() {
    # Old releases did not set SO_REUSEADDR. Wait out the last HTTPS connection.
    for attempt in {1..75}; do
        if [[ -z $(ss -Htan 'sport = :9443') ]]; then return 0; fi
        sleep 1
    done
    echo "Port 9443 is still busy." >&2
    return 1
}
rollback() {
    trap - EXIT
    set +e
    echo "Switch failed, restoring previous services. Backup retained in $saved."
    cp -a "$saved/50-developer.conf" "$course"
    cp -a "$saved/$worker.service" "$desktop"
    systemctl daemon-reload
    systemctl stop "$site"
    wait_for_port
    systemctl reset-failed "$worker" "$site"
    systemctl restart "$worker" "$site"
}
trap 'rc=$?; rollback; exit "$rc"' EXIT
systemctl stop "$site" "$worker"
mkdir "$saved/course"
cp -a "$data/course.db" "$saved/course/"
for suffix in -wal -shm -journal; do
    if [[ -f $data/course.db$suffix ]]; then cp -a "$data/course.db$suffix" "$saved/course/"; fi
done
cp -a "$workspace" "$saved/"
if [[ $mode == install ]]; then
docker run --rm --network none --read-only --cap-drop ALL --security-opt=no-new-privileges \
    -v "$data:/data" --entrypoint python "$image" -B -c 'import sqlite3
from webjects import Storage, welcome
with sqlite3.connect("/data/course.db.security.db") as sessions:
    sessions.execute("DELETE FROM sessions WHERE name=?",("skremer",))
with Storage("/data/course.db") as db, db.transaction():
    welcome.initialize(db)
    welcome.grant(db,"skremer")
    db.check_integrity()'
fi
sed -i "s/$old/$image/" "$course" "$desktop"
systemctl daemon-reload
wait_for_port
systemctl start "$worker" "$site"
check() {
    curl -fsS --max-time 4 --noproxy '*' --resolve "$host:443:127.0.0.1" "https://$host/" | grep -F '<template id="welcome">' >/dev/null
}
for i in {1..20}; do if check 2>/dev/null; then break; fi; sleep 1; done
check
for service in "$site" "$worker"; do
    [[ $(docker inspect -f '{{.Image}}' "$service") == "$image" ]]
done
docker exec "$site" python -B -c 'from webjects import Storage,developer,welcome
with Storage("/data/course.db",readonly=True) as db:
    assert developer.member(db,"skremer") and welcome.publisher(db,"skremer")
    result=developer.interact("/bridge","skremer",{"inspect":["application","welcomePage"]})
    assert {"heading","message"} <= {row["key"] for row in result["view"]["rows"]}'
if [[ $mode == toolbar ]]; then
    docker exec "$site" grep -F '.top>button:not(#help){color:#162842' images/academic-002/style.css
fi
if [[ $mode == redirect || $mode == cookies || $mode == content || $mode == administration || $mode == discussions || $mode == requests ]]; then
    probe=(curl -sS --max-time 8 --noproxy '*' --resolve "$host:443:127.0.0.1" -o /dev/null)
    [[ $("${probe[@]}" -w '%{http_code} %{redirect_url}' "https://$host/developer") == "303 https://$host/" ]]
    [[ $("${probe[@]}" -w '%{http_code}' "https://$host/developer/style.css") == 401 ]]
    echo "Developer sign-in redirect verified."
fi
if [[ $mode == cookies ]]; then
    fetch=(curl -fsS --max-time 8 --noproxy '*' --resolve "$host:443:127.0.0.1")
    "${fetch[@]}" "https://$host/course.js" | grep -F 'How Helpdesk uses cookies' >/dev/null
    "${fetch[@]}" "https://$host/course.css" | grep -F '.cookie-notice' >/dev/null
    "${fetch[@]}" "https://$host/" | grep -F 'id="course-footer"' >/dev/null
fi
if [[ $mode == content || $mode == administration || $mode == discussions || $mode == requests ]]; then
    expected=academic-003
    if [[ $mode == administration || $mode == discussions || $mode == requests ]]; then
        expected=academic-004
        if [[ $mode == discussions || $mode == requests ]]; then
            expected=academic-005
            if [[ $mode == requests ]]; then
                expected=academic-006
                curl -fsS --max-time 8 --noproxy '*' --resolve "$host:443:127.0.0.1" "https://$host/course.js" | grep -F 'Request special consideration' >/dev/null
            fi
            curl -fsS --max-time 8 --noproxy '*' --resolve "$host:443:127.0.0.1" "https://$host/course.js" | grep -F 'Claim for 15 minutes' >/dev/null
        fi
        curl -fsS --max-time 8 --noproxy '*' --resolve "$host:443:127.0.0.1" "https://$host/course.js" | grep -F 'Review classlist' >/dev/null
    fi
    docker exec "$site" python -B -c 'import sys
from webjects import Storage, developer, welcome
with Storage("/data/course.db",readonly=True) as db:
    for component,keys in welcome.FIELDS.items():
        review = welcome.review(db,"skremer",component)
        assert review["history"] and review["canPublish"] and developer.STARTER.name==sys.argv[1]
        for key in keys:
            field = developer.interact("/bridge","skremer",{"inspect":["application",component,key]})["view"]
            assert field["edit"] and field["kind"]=="str"
        view = developer.interact("/bridge","skremer",{"inspect":["application",component]})["view"]
        assert set(keys) <= {row["key"] for row in view["rows"] if row["kind"]=="str"}' "$expected"
    curl -fsS --max-time 8 --noproxy '*' --resolve "$host:443:127.0.0.1" "https://$host/" | grep -F 'id="cookie-disclosure"' >/dev/null
fi
trap - EXIT
echo "Welcome page editor verified."
