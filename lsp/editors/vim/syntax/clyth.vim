" SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
" SPDX-License-Identifier: MIT
if exists('b:current_syntax')
  finish
endif
syntax keyword clythKeyword struct intrinsic_struct protocol constructor private public import extern return if else while for new clythroutine run as
syntax keyword clythType bool int32 uint32 uint64 void string view Vector List Map Set Routine
syntax keyword clythLiteral true false null
syntax region clythString start=/"/ skip=/\\./ end=/"/
syntax match clythNumber /\<\d\+\>/
syntax match clythComment +//.*$+
syntax region clythComment start=+/\*+ end=+\*/+
highlight default link clythKeyword Keyword
highlight default link clythType Type
highlight default link clythString String
highlight default link clythNumber Number
highlight default link clythLiteral Constant
highlight default link clythComment Comment
let b:current_syntax = 'clyth'
