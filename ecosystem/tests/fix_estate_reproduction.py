# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
from pathlib import Path
root=Path('ecosystem-pass/source/compiler')
p=root/'clyth/bootstrap-v1/internal/compiler/lowering/llvm_ownership.clyth';s=p.read_text()
a='if candidate!="null" {string has=next_register(lowerer);string chosen=next_register(lowerer);raw_line(lowerer,`  ${has} = icmp ne ptr ${candidate}, null`);raw_line(lowerer,`  ${chosen} = select i1 ${has}, ptr ${candidate}, ptr ${fallback}`);handle=chosen}'
b='if candidate!="null" {string estate=next_register(lowerer);raw_line(lowerer,`  ${estate} = call ptr @clyth_estate_of(ptr ${candidate})`);string has=next_register(lowerer);string chosen=next_register(lowerer);raw_line(lowerer,`  ${has} = icmp ne ptr ${estate}, null`);raw_line(lowerer,`  ${chosen} = select i1 ${has}, ptr ${estate}, ptr ${fallback}`);handle=chosen}'
assert s.count(a)==1;s=s.replace(a,b)
s=s.replace('string candidate=`%estate.candidate.${i}`;string has=', 'string candidate=`%estate.candidate.${i}`;string estate=`%estate.resolved.${i}`;string has=')
a='`  ${candidate} = load ptr, ptr ${cell}`+"\\n"+`  ${has} = icmp ne ptr ${candidate}, null`+"\\n"+`  ${chosen} = select i1 ${has}, ptr ${candidate}, ptr ${fallback}`'
b='`  ${candidate} = load ptr, ptr ${cell}`+"\\n"+`  ${estate} = call ptr @clyth_estate_of(ptr ${candidate})`+"\\n"+`  ${has} = icmp ne ptr ${estate}, null`+"\\n"+`  ${chosen} = select i1 ${has}, ptr ${estate}, ptr ${fallback}`'
assert s.count(a)==1;s=s.replace(a,b);p.write_text(s)
p=root/'clyth/bootstrap-v1/internal/compiler/lowering/llvm_lowering.clyth';s=p.read_text();a='if result.mecc_enabled {lowerer.declarations["clyth_estate_adopt"]';b='if result.mecc_enabled {lowerer.declarations["clyth_estate_of"]="declare ptr @clyth_estate_of(ptr)";lowerer.declarations["clyth_estate_adopt"]';assert s.count(a)==1;p.write_text(s.replace(a,b))
p=root/'go/internal/compiler/llvm_estates.go';s=p.read_text();a='''			if candidate != "null" {
				has := l.next_register()''';b='''			if candidate != "null" {
				estate := l.next_register()
				l.line("%s = call ptr @clyth_estate_of(ptr %s)", estate, candidate)
				has := l.next_register()''';assert s.count(a)==1;s=s.replace(a,b).replace('has, candidate)','has, estate)').replace('chosen, has, candidate, fallback)','chosen, has, estate, fallback)');p.write_text(s)
p=root/'go/internal/compiler/llvm_native_callback.go';s=p.read_text();s=s.replace('candidate := fmt.Sprintf("%%estate.candidate.%d", i)','candidate := fmt.Sprintf("%%estate.candidate.%d", i)\n\t\t\testate := fmt.Sprintf("%%estate.resolved.%d", i)');a='body += fmt.Sprintf("  %s = icmp ne ptr %s, null\\n", has, candidate)';b='body += fmt.Sprintf("  %s = call ptr @clyth_estate_of(ptr %s)\\n", estate, candidate)\n\t\t\tbody += fmt.Sprintf("  %s = icmp ne ptr %s, null\\n", has, estate)';assert s.count(a)==1;s=s.replace(a,b).replace('chosen, has, candidate, fallback)','chosen, has, estate, fallback)');p.write_text(s)
p=root/'go/internal/compiler/llvm_lowering.go';s=p.read_text();a='lowerer.declarations["clyth_estate_target"] =';b='lowerer.declarations["clyth_estate_of"] = "declare ptr @clyth_estate_of(ptr)"\n\t\tlowerer.declarations["clyth_estate_target"] =';assert s.count(a)==1;p.write_text(s.replace(a,b))
