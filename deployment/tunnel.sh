# Sourced by the cutover and the legacy browser launcher.
host=helpdesk.socs.uoguelph.ca
opts=(-o StrictHostKeyChecking=yes -o BatchMode=yes)
open_tunnel() {
    local dest=${1:-8443}
    work=$(mktemp -d /tmp/webjects-tunnel.XXXXXXXX)
    if ! ssh "${opts[@]}" -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
        -o ServerAliveCountMax=3 -M -S "$work/socket" -E "$work/ssh.log" -fNT \
        -L "127.0.0.1:8443:127.0.0.1:$dest" helpdesk; then
        if [[ -f $work/ssh.log ]]; then tail -4 "$work/ssh.log"; unlink "$work/ssh.log"; fi
        rmdir "$work" || :
        echo "Could not open the SSH tunnel. Close any previous legacy browser launcher." >&2
        return 1
    fi
}
close_tunnel() {
    ssh -S "$work/socket" -O exit helpdesk >/dev/null 2>&1 || :
    if [[ -f $work/ssh.log ]]; then unlink "$work/ssh.log"; fi
    rmdir "$work" 2>/dev/null || :
}
legacy_check() {
    curl --noproxy '*' --resolve "$host:8443:127.0.0.1" --max-time 6 -fsS \
        "https://$host:8443/" | grep -i '<html' >/dev/null
}
