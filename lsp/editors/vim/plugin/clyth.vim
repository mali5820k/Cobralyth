" SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
" SPDX-License-Identifier: MIT
if exists('g:loaded_clyth_lsp_adapter')
  finish
endif
let g:loaded_clyth_lsp_adapter = 1
augroup clyth_lsp
  autocmd!
  autocmd User lsp_setup if executable('clyth-lsp') | call lsp#register_server({'name':'clyth', 'cmd':{server_info->['clyth-lsp']}, 'allowlist':['clyth']}) | endif
augroup END
