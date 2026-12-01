#!/usr/bin/env python3
"""Gerador do relmap.pkl -- resolve CHECKLIST.md pendente #1.

O relmap.pkl existente (1.022.696 entradas, dict va -> va, chaves no
intervalo 0xa55af80-0xb3403e8, 100% alinhadas a 8) nao tinha gerador
versionado na arvore (CHECKLIST.md C10). Este script documenta e
reproduz a receita mais provavel para esse formato: ele e a tabela de
relocacoes RELATIVE do segmento dinamico de um .so arm64 (PIE),
reindexada como {endereco_do_slot: valor_apos_relocacao}.

Em um ELF arm64 com PIE, todo ponteiro global embutido em .data.rel.ro
ou .data (vtables, arrays de ponteiro, strings apontadas por struct,
etc.) nao e gravado como valor final no arquivo -- ele so existe como
uma entrada na tabela de relocacao (.rela.dyn, tipo R_AARCH64_RELATIVE
ou a variante compactada .relr.dyn), e o valor real so aparece quando o
loader aplica a relocacao em tempo de carga. Isso explica por que o
parser (il2cpp_dump2.py / il2cpp_dump3.py) nao consegue ler esses
ponteiros direto do arquivo via v2o()+struct.unpack e precisa de
relmap.pkl como uma tabela auxiliar: ela e exatamente essa relocacao,
pre-computada, para nao precisar reimplementar o parsing do .dynamic
toda vez.

ATENCAO (ground_truth do projeto): isto NAO foi executado aqui contra
o libil2cpp.so real -- nao ha acesso de shell a maquina onde o arquivo
mora nesta conversa. O metodo (parsing de .rela.dyn / .relr.dyn padrao
ELF64) e padrao e nao inventado, mas o resultado so vira fato apos
voce rodar e comparar com o relmap.pkl existente (ver validate() abaixo).

Uso:
    python build_relmap.py                # gera relmap.new.pkl
    python build_relmap.py --validate      # compara com relmap.pkl existente
"""
import struct, pickle, os, sys

WS = r"C:\Users\User\Documents\deepseek-harness\default-workspace\servicos-re\demo\target"
SO = os.path.join(WS, "libil2cpp.so")
OUT = os.path.join(WS, "relmap.new.pkl")
EXISTING = os.path.join(WS, "relmap.pkl")

DT_RELA = 7
DT_RELASZ = 8
DT_RELAENT = 9
DT_RELR = 0x6fffffba      # DT_RELR (SHT_RELR compact format, API 30+)
DT_RELRSZ = 0x6fffffb9
DT_RELRENT = 0x6fffffbb
DT_NULL = 0

R_AARCH64_RELATIVE = 1027


def parse_elf(data):
    e_phoff = struct.unpack_from('<Q', data, 0x20)[0]
    e_phentsize = struct.unpack_from('<H', data, 0x36)[0]
    e_phnum = struct.unpack_from('<H', data, 0x38)[0]

    loads = []
    dyn_off = dyn_sz = None
    for i in range(e_phnum):
        o = e_phoff + i * e_phentsize
        p_type, p_flags, p_off, p_va, p_pa, p_fsz, p_msz, _ = struct.unpack_from('<IIQQQQQI', data, o)
        if p_type == 1:  # PT_LOAD
            loads.append((p_va, p_off, p_fsz))
        elif p_type == 2:  # PT_DYNAMIC
            dyn_off, dyn_sz = p_off, p_fsz
    if dyn_off is None:
        raise RuntimeError("PT_DYNAMIC not found -- is this really a .so?")
    return loads, dyn_off, dyn_sz


def v2o(loads, va):
    for v, o, sz in loads:
        if v <= va < v + sz:
            return o + (va - v)
    return None


def read_dynamic(data, dyn_off, dyn_sz):
    tags = {}
    n = dyn_sz // 16
    for i in range(n):
        o = dyn_off + i * 16
        d_tag, d_val = struct.unpack_from('<qQ', data, o)
        if d_tag == DT_NULL:
            break
        tags.setdefault(d_tag, d_val)
    return tags


def build_from_rela(data, loads, rela_off, rela_sz, relaent=24):
    """DT_RELA: Elf64_Rela {r_offset, r_info, r_addend}, 24 bytes each."""
    rel = {}
    n = rela_sz // relaent
    skipped_non_relative = 0
    for i in range(n):
        o = rela_off + i * relaent
        r_offset, r_info, r_addend = struct.unpack_from('<QQq', data, o)
        r_type = r_info & 0xFFFFFFFF
        if r_type != R_AARCH64_RELATIVE:
            skipped_non_relative += 1
            continue
        rel[r_offset] = r_addend & 0xFFFFFFFFFFFFFFFF
    return rel, skipped_non_relative


def build_from_relr(data, loads, relr_off, relr_sz, relrent=8):
    """DT_RELR compact format (see glibc/bionic elf.h):
    a sequence of u64 'where' entries (even -> absolute address,
    sets a running base) followed by zero or more bitmap words
    (odd -> bit i set means base + 1 + i*8 is also a relative slot).
    Addend for all of these = the *current* value stored at that slot
    in the file (R_AARCH64_RELATIVE via RELR always relocates in place:
    addend is read from the slot itself, pre-relocation).
    """
    rel = {}
    n = relr_sz // relrent
    i = 0
    base = 0
    entries = struct.unpack_from(f'<{n}Q', data, relr_off)
    while i < n:
        entry = entries[i]
        if entry & 1 == 0:
            base = entry
            off = v2o(loads, base)
            if off is not None:
                val = struct.unpack_from('<Q', data, off)[0]
                rel[base] = val
            i += 1
            base += 8
            # consume following bitmap words
            while i < n and entries[i] & 1 == 1:
                bitmap = entries[i]
                bit_base = base
                bm = bitmap >> 1
                bit = 0
                while bm:
                    if bm & 1:
                        slot = bit_base + bit * 8
                        off = v2o(loads, slot)
                        if off is not None:
                            val = struct.unpack_from('<Q', data, off)[0]
                            rel[slot] = val
                    bm >>= 1
                    bit += 1
                base = bit_base + 63 * 8
                i += 1
        else:
            # stray bitmap word with no preceding base; malformed, stop
            break
    return rel


def main():
    data = open(SO, 'rb').read()
    loads, dyn_off, dyn_sz = parse_elf(data)
    tags = read_dynamic(data, dyn_off, dyn_sz)

    rel = {}
    source = []

    if DT_RELA in tags and DT_RELASZ in tags:
        rela_va = tags[DT_RELA]
        rela_off = v2o(loads, rela_va)
        relaent = tags.get(DT_RELAENT, 24)
        if rela_off is not None:
            r, skipped = build_from_rela(data, loads, rela_off, tags[DT_RELASZ], relaent)
            rel.update(r)
            source.append(f'DT_RELA: {len(r)} entries (skipped {skipped} non-RELATIVE)')

    if DT_RELR in tags and DT_RELRSZ in tags:
        relr_va = tags[DT_RELR]
        relr_off = v2o(loads, relr_va)
        relrent = tags.get(DT_RELRENT, 8)
        if relr_off is not None:
            r = build_from_relr(data, loads, relr_off, tags[DT_RELRSZ], relrent)
            rel.update(r)
            source.append(f'DT_RELR: {len(r)} entries')

    if not source:
        print('Nenhuma tag DT_RELA/DT_RELR encontrada no .dynamic -- formato')
        print('inesperado, nao gerei nada. Tags presentes:', sorted(hex(t) for t in tags))
        return 1

    print('Fontes usadas:', '; '.join(source))
    print('Total de entradas:', len(rel))
    if rel:
        lo, hi = min(rel), max(rel)
        print(f'Faixa de chaves: 0x{lo:x} - 0x{hi:x}')
        misaligned = sum(1 for k in rel if k % 8 != 0)
        print('Chaves nao alinhadas a 8:', misaligned)

    with open(OUT, 'wb') as f:
        pickle.dump(rel, f)
    print('Escrito em', OUT)
    print('Rode com --validate para comparar com o relmap.pkl existente.')
    return 0


def validate():
    if not os.path.exists(OUT):
        print('Rode sem --validate primeiro para gerar relmap.new.pkl')
        return 1
    with open(OUT, 'rb') as f:
        new = pickle.load(f)
    with open(EXISTING, 'rb') as f:
        old = pickle.load(f)
    print(f'existente: {len(old)} entradas | novo: {len(new)} entradas')
    common = set(old) & set(new)
    print(f'chaves em comum: {len(common)}')
    mismatches = [k for k in common if old[k] != new[k]]
    print(f'chaves em comum com valor diferente: {len(mismatches)}')
    if mismatches[:5]:
        for k in mismatches[:5]:
            print(f'  0x{k:x}: existente=0x{old[k]:x} novo=0x{new[k]:x}')
    only_old = set(old) - set(new)
    only_new = set(new) - set(old)
    print(f'so no existente: {len(only_old)} | so no novo: {len(only_new)}')
    if len(mismatches) == 0 and len(common) == len(old) == len(new):
        print('MATCH TOTAL: build_relmap.py reproduz o relmap.pkl existente.')
    else:
        print('NAO bate 100%: documentar a diferenca antes de substituir relmap.pkl.')
    return 0


if __name__ == '__main__':
    if '--validate' in sys.argv:
        sys.exit(validate())
    sys.exit(main())
