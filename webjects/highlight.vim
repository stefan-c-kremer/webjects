" Only the bundled syntax specification is sourced. The draft is buffer data.
set encoding=utf-8 nomodeline noswapfile noundofile nobackup
let &runtimepath = $VIMRUNTIME
let s:lines = json_decode(readfile('/dev/stdin', 'b')[0])
call setline(1, s:lines)
execute 'source ' . fnameescape(expand('<sfile>:p:h') . '/webjects-python.vim')
setlocal synmaxcol=0
syntax sync fromstart
let s:groups = []
for s:lnum in range(1, line('$'))
  let s:cols = range(1, strlen(getline(s:lnum)))
  call add(s:groups, map(s:cols, 'synIDattr(synIDtrans(synID(s:lnum, v:val, 1)), "name")'))
endfor
call writefile([json_encode(s:groups)], $WEBJECTS_COLORS, 'b')
qa!
