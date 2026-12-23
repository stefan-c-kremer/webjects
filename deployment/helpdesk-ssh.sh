# Drop only the known sshd notice. A remote PTY merges stderr into stdout.
# Pass prompts through immediately, including those without a newline.
helpdesk_output() {
    /usr/bin/perl -e '
        $|=1;
        my $notice = "Could not chdir to home directory /home/faculty/skremer: No such file or directory";
        my $pending = "";
        while (sysread(STDIN, my $buffer, 8192)) {
            $pending .= $buffer;
            $pending =~ s/^\Q$notice\E\r?\n//mg;
            my $pos = rindex($pending, "\n") + 1;
            my $tail = substr($pending,$pos);
            if (length($tail) && index($notice."\r", $tail) == 0) {
                print substr($pending,0,$pos);
                $pending = $tail;
            } else {
                print $pending;
                $pending = "";
            }
        }
        print $pending;
    '
}
helpdesk_ssh() {
    if [[ $1 == -t ]]; then
        command ssh "$@" 2> >(helpdesk_output >&2) > >(helpdesk_output)
    else
        command ssh "$@" 2> >(helpdesk_output >&2)
    fi
}
