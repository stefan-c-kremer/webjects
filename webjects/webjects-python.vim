" Python method syntax for Webjects. Source this file in a Python buffer.
if !exists('b:current_syntax')
  runtime syntax/python.vim
endif
setlocal tabstop=2 shiftwidth=2 softtabstop=2 expandtab
syntax keyword webjectsReceiver self cls
syntax keyword webjectsConstant True False None NotImplemented
syntax match webjectsOperator /[-+*=\/%<>!&|^~@:]/
syntax match webjectsDelimiter /[(){}\[\],.]/
highlight default link webjectsReceiver Identifier
highlight default link webjectsConstant Constant
highlight default link webjectsOperator Operator
highlight default link webjectsDelimiter Delimiter
