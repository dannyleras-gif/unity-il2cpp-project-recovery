#!/usr/bin/env python3
"""IL2CPP v31 metadata parser -> dump with method RVAs (correct struct layouts).

v3 changes vs il2cpp_dump2.py (see CHECKLIST.md pendente #3 e #5):
  - FIX C1/C2/C3 (CHECKLIST.md): f[9] is slot(u16 low) | paramCount(u16 high).
    v2 read `f[9] & 0xFFFF`, which is the vtable SLOT, not the parameter count.
    v3 reads paramcount = (f[9] >> 16) & 0xFFFF and keeps slot separately.
  - FIX L2 (CHECKLIST.md): TypeDef.parentIndex (f[4] in the TYPE layout) was
    parsed but discarded. v3 stores it and resolves the parent type name when
    possible, so inheritance (Player -> NetworkAIPawn -> COWReplicationEntity)
    comes from the dump instead of being asserted by hand.
  - FIX L4 (CHECKLIST.md): dump.cs and stats.json now carry a provenance
    header: parser version/hash, sha256 of global-metadata.dat and
    libil2cpp.so, and UTC timestamp of the run. Needed because CHECKLIST.md
    C12 notes no hash was ever attached to a dump before this.

NOT changed / NOT done here (left for CHECKLIST.md pendente #1, #2):
  - relmap.pkl is still read as-is (pickle.load, no fallback). This script
    does not regenerate it; see RELMAP_GENERATOR.md + build_relmap.py.
  - This script has not been executed against the real global-metadata.dat /
    libil2cpp.so in this chat (no shell access to the machine that holds
    them). Run it yourself and compare method/type counts against
    dump/stats.json from v2 before trusting the new dump.cs.

Layouts (v31):
  MethodDef  40B: nameIndex, declaringType, returnType, returnParameterToken,
                  parameterStart, genericContainerIndex, EXTRA, token,
                  flags(u16)|iflags(u16), slot(u16)|paramCount(u16)
  TypeDef    88B: nameIndex, namespaceIndex, byvalTypeIndex, declaringTypeIndex,
                  parentIndex, elementTypeIndex, genericContainerIndex, flags(u32),
                  fieldStart, methodStart, eventStart, propertyStart, nestedTypesStart,
                  interfacesStart, vtableStart, interfaceOffsetsStart,
                  method_count(u16), property_count(u16), field_count(u16),
                  event_count(u16), nested_type_count(u16), vtable_count(u16),
                  interfaces_count(u16), interface_offsets_count(u16),
                  bitfield(u32), token(u32)
  ImageDef   40B: nameIndex, assemblyIndex, typeStart, typeCount, exportedTypeStart,
                  exportedTypeCount, entryPointIndex, token(u32),
                  customAttributeStart, customAttributeCount
  FieldDef   12B: nameIndex, typeIndex, token
"""
import struct, json, os, pickle, hashlib, datetime

PARSER_VERSION = "il2cpp_dump3.py v3.0.0"

WS = r"C:\Users\User\Documents\deepseek-harness\default-workspace\servicos-re\demo\target"
META = os.path.join(WS, "global-metadata.dat")
SO = os.path.join(WS, "libil2cpp.so")
OUT = os.path.join(WS, "dump")

HDR_FIELDS = [
 'sanity','version','stringLiteralOffset','stringLiteralCount',
 'stringLiteralDataOffset','stringLiteralDataCount','stringOffset','stringCount',
 'eventsOffset','eventsCount','propertiesOffset','propertiesCount',
 'methodsOffset','methodsCount','parameterDefaultValuesOffset','parameterDefaultValuesCount',
 'fieldDefaultValuesOffset','fieldDefaultValuesCount','fieldAndParameterDefaultValueDataOffset',
 'fieldAndParameterDefaultValueDataCount','fieldMarshaledSizesOffset','fieldMarshaledSizesCount',
 'parametersOffset','parametersCount','fieldsOffset','fieldsCount',
 'genericParametersOffset','genericParametersCount','genericParameterConstraintsOffset',
 'genericParameterConstraintsCount','genericContainersOffset','genericContainersCount',
 'nestedTypesOffset','nestedTypesCount','interfacesOffset','interfacesCount',
 'vtableMethodsOffset','vtableMethodsCount','interfaceOffsetsOffset','interfaceOffsetsCount',
 'typeDefinitionsOffset','typeDefinitionsCount','imagesOffset','imagesCount',
 'assembliesOffset','assembliesCount','fieldRefsOffset','fieldRefsCount',
 'referencedAssembliesOffset','referencedAssembliesCount','attributeDataOffset',
 'attributeDataCount','attributeDataRangeOffset','attributeDataRangeCount',
 'unresolvedVirtualCallParameterTypesOffset','unresolvedVirtualCallParameterTypesCount',
 'unresolvedVirtualCallParameterRangesOffset','unresolvedVirtualCallParameterRangesCount',
 'windowsRuntimeTypeNamesOffset','windowsRuntimeTypeNamesSize','windowsRuntimeStringsOffset',
 'windowsRuntimeStringsSize','exportedTypeDefinitionsOffset','exportedTypeDefinitionsCount',
]

METH = '<10i'     # 40
TYPE = '<16i8H2I'   # 88
IMAGE = '<8i2I'     # 40
FIELD = '<3i'       # 12

METH_SZ = struct.calcsize(METH)   # 40
TYPE_SZ = struct.calcsize(TYPE)   # 88
IMAGE_SZ = struct.calcsize(IMAGE) # 40

assert METH_SZ == 40, METH_SZ
assert TYPE_SZ == 88, TYPE_SZ
assert IMAGE_SZ == 40, IMAGE_SZ


def sha256_of(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def self_hash():
    try:
        return sha256_of(__file__)
    except Exception:
        return "unknown"


def load():
    data = open(META, 'rb').read()
    vals = struct.unpack_from('<' + 'i' * len(HDR_FIELDS), data, 0)
    return data, dict(zip(HDR_FIELDS, vals))


def mk_str(hdr, data):
    base, limit = hdr['stringOffset'], hdr['stringCount']

    def g(i):
        if i < 0 or i >= limit:
            return None
        off = base + i
        end = data.find(b'\x00', off, off + 200)
        if end < 0:
            return None
        try:
            return data[off:end].decode('utf-8')
        except UnicodeDecodeError:
            return None
    return g


def parse_elf_map(so):
    """vaddr -> file offset for all PT_LOAD segments."""
    e_phoff = struct.unpack_from('<Q', so, 0x20)[0]
    e_phentsize = struct.unpack_from('<H', so, 0x36)[0]
    e_phnum = struct.unpack_from('<H', so, 0x38)[0]
    loads = []
    for i in range(e_phnum):
        o = e_phoff + i * e_phentsize
        p_type, p_flags, p_off, p_va, p_pa, p_fsz, p_msz, _ = struct.unpack_from('<IIQQQQQI', so, o)
        if p_type == 1:
            loads.append((p_va, p_off, p_fsz))
    return loads


def v2o(loads, va):
    for v, o, sz in loads:
        if v <= va < v + sz:
            return o + (va - v)
    return None


def main():
    data, hdr = load()
    print('version', hdr['version'])
    if hdr['version'] != 31:
        print('WARN: expected metadata v31')

    # --- adaptação por versão de metadata (evidência-driven, demo v29) ---
    global METH, METH_SZ
    VER = hdr['version']
    if VER == 29:
        METH, METH_SZ = '<8i', 32   # v29 (calibrado por sonda empírica, 5000/5000): f[5]=token, f[7]=slot|paramCount
        TOK_I, SP_I = 5, 7
    elif VER == 31:
        METH, METH_SZ = '<10i', 40  # f[7]=token, f[9]=slot|paramCount
        TOK_I, SP_I = 7, 9
    else:
        TOK_I, SP_I = 7, 9          # não testado: tenta layout v31

    gs = mk_str(hdr, data)
    SO_D = open(SO, 'rb').read()
    loads = parse_elf_map(SO_D)

    relmap_path = os.path.join(WS, 'relmap.pkl')
    with open(relmap_path, 'rb') as rf:
        rel = pickle.load(rf)

    def rd_va(va, n=8):
        r = rel.get(va)
        if r is not None:
            return r
        o = v2o(loads, va)
        if o is None:
            return None
        return struct.unpack_from('<Q', SO_D, o)[0]

    ro_lo, ro_hi = None, None  # faixa .rodata específica de um jogo — removida na demo (genérico)

    def dll_name(v):
        if v is None:
            return None
        o = v2o(loads, v)
        if o is None:
            return None
        end = SO_D.find(b'\x00', o, o + 64)
        if end < 0:
            return None
        try:
            s = SO_D[o:end].decode('ascii')
        except UnicodeDecodeError:
            return None
        return s if s.endswith('.dll') else None

    # --- modules: descoberta DINÂMICA do array codeGenModules (antes era
    # hardcoded 0xaab08b0 do jogo ff-money). Padrão: run de n_img slots
    # contíguos (+8) no relmap, cujo valor aponta para struct cujo primeiro
    # ponteiro é uma string ".dll" (Il2CppCodeGenModule). ---
    n_img = hdr['imagesCount'] // IMAGE_SZ
    keys_sorted = sorted(rel)
    kset = set(keys_sorted)
    probe = min(n_img, 12)
    need = max(4, probe // 2)
    slot0 = None
    for k in keys_sorted:
        if (k + 8 * (n_img - 1)) not in kset:
            continue
        hits = 0
        for j in range(probe):
            mv = rel.get(k + 8 * j)
            if mv is not None and dll_name(rd_va(mv)):
                hits += 1
        if hits >= need:
            slot0 = k
            break
    mods = []
    if slot0 is not None:
        for j in range(n_img):
            s = slot0 + 8 * j
            if s not in rel:
                break
            mv = rel[s]
            mods.append((dll_name(rd_va(mv)), mv))
    print('modules:', len(mods), '| codeGenModules @', hex(slot0) if slot0 else 'NAO ENCONTRADO')

    n_meth = hdr['methodsCount'] // METH_SZ
    n_type = hdr['typeDefinitionsCount'] // TYPE_SZ
    n_img = hdr['imagesCount'] // IMAGE_SZ
    print(f'methods={n_meth} types={n_type} images={n_img}')

    images = []
    for i in range(n_img):
        o = hdr['imagesOffset'] + i * IMAGE_SZ
        f = struct.unpack_from(IMAGE, data, o)
        images.append(dict(idx=i, name=gs(f[0]), type_start=f[2], type_count=f[3]))
    for im in images:
        print(f'  img {im["idx"]}: {im["name"]} [{im["type_start"]}+{im["type_count"]}]')

    if len(mods) == n_img:
        for im, m in zip(images, mods):
            if im['name'] and m[0] and im['name'].lower() != m[0].lower():
                print(f'  MISMATCH img{im["idx"]} {im["name"]} vs mod {m[0]}')
        print('  module/image alignment: by-order assumption checked above')

    # --- methods + types ---
    # f[8] = flags(u16) | iflags(u16); f[9] = slot(u16, low) | paramCount(u16, high)
    # (CHECKLIST.md C1-C4: low half is the vtable slot -- 0xFFFF means "no slot" and
    # covers 77.9% of methods; high half has a plausible monotonically-decaying
    # arity distribution and its sum matches parametersCount/8.)
    methods = []
    for i in range(n_meth):
        o = hdr['methodsOffset'] + i * METH_SZ
        f = struct.unpack_from(METH, data, o)
        sp = f[SP_I]
        slot_v = sp & 0xFFFF
        paramcount = (sp >> 16) & 0xFFFF
        methods.append((gs(f[0]), f[1], f[TOK_I], f[SP_I - 1], paramcount, slot_v))

    types = []
    for i in range(n_type):
        o = hdr['typeDefinitionsOffset'] + i * TYPE_SZ
        f = struct.unpack_from(TYPE, data, o)
        types.append(dict(name=gs(f[0]), ns=gs(f[1]), parent_index=f[4],
                          method_start=f[9], method_count=f[16],
                          field_count=f[18], token=f[25]))

    def type_label(idx):
        if idx is None or idx < 0 or idx >= n_type:
            return None
        t = types[idx]
        ns = t['ns'] or ''
        nm = t['name'] or f'<type#{idx}>'
        return f'{ns}.{nm}' if ns else nm

    sane = sum(1 for m in methods[:5000] if m[0] and 0x06000000 <= m[2] <= 0x06FFFFFF)
    print(f'sanity methods: {sane}/5000 have name+token')
    sane_t = sum(1 for t in types[:3000] if t['name'] and 0x02000000 <= (t['token'] or 0) <= 0x02FFFFFF)
    print(f'sanity types: {sane_t}/3000 have name+token')

    img_ptrs = {}
    by_name = {}
    for nm, mv in mods:
        if nm:
            by_name[nm.lower()] = mv
    for im in images:
        if not im['name']:
            continue
        mv = by_name.get(im['name'].lower())
        if mv is None:
            continue
        cnt_o = v2o(loads, mv + 8)
        if cnt_o is None:
            continue
        cnt = struct.unpack_from('<I', SO_D, cnt_o)[0]
        arr_va = rd_va(mv + 16)
        if not arr_va or not cnt or cnt > 500000:
            continue
        ptrs = []
        for k in range(cnt):
            p = rd_va(arr_va + k * 8)
            if p is None:
                break
            ptrs.append(p)
        if len(ptrs) == cnt:
            img_ptrs[im['idx']] = ptrs
        else:
            print(f'  mod {im["name"]}: short read {len(ptrs)}/{cnt}')
    print(f'images with ptr arrays: {len(img_ptrs)} / {n_img}')

    os.makedirs(OUT, exist_ok=True)
    idx_of_type = [None] * n_type
    for im in images:
        for t in range(im['type_start'], im['type_start'] + im['type_count']):
            if 0 <= t < n_type:
                idx_of_type[t] = im['idx']

    now = datetime.datetime.utcnow().isoformat() + 'Z'
    try:
        meta_hash = sha256_of(META)
    except Exception as e:
        meta_hash = f'ERROR:{e}'
    try:
        so_hash = sha256_of(SO)
    except Exception as e:
        so_hash = f'ERROR:{e}'
    try:
        relmap_hash = sha256_of(relmap_path)
    except Exception as e:
        relmap_hash = f'ERROR:{e}'

    provenance = (
        f'// provenance: parser={PARSER_VERSION} self_sha256={self_hash()}\n'
        f'// provenance: generated_utc={now}\n'
        f'// provenance: global-metadata.dat sha256={meta_hash}\n'
        f'// provenance: libil2cpp.so sha256={so_hash}\n'
        f'// provenance: relmap.pkl sha256={relmap_hash}\n'
        f'// provenance: methods={n_meth} types={n_type} images={n_img} modules={len(mods)}\n'
        f'// known-open-issue: inheritance resolved only to one parent_index level,\n'
        f'//   not validated against a live object (CHECKLIST.md H4).\n'
        f'// known-open-issue: field offsets are NOT in this dump (CHECKLIST.md item 3\n'
        f'//   under ESP_MAPA_ENTIDADES.md) -- this file gives method RVAs only.\n\n'
    )

    with open(os.path.join(OUT, 'dump.cs'), 'w', encoding='utf-8') as fh:
        fh.write(provenance)
        for ti, t in enumerate(types):
            img = idx_of_type[ti]
            ptrs = img_ptrs.get(img, [])
            parent = type_label(t['parent_index'])
            parent_s = f' : {parent}' if parent else ''
            fh.write(f'// {images[img]["name"] if img is not None else "?"} :: {t["ns"]}.{t["name"]}{parent_s}\n')
            for k in range(t['method_count']):
                mi = t['method_start'] + k
                if mi >= n_meth:
                    break
                nm, _dt, tok, flags, pcnt, slot_v = methods[mi]
                if not nm or not tok:
                    continue
                comp = tok & 0xFFFFFF
                rva = ptrs[comp - 1] if 0 < comp <= len(ptrs) else None
                slot_s = f', slot={slot_v}' if slot_v != 0xFFFF else ''
                if rva:
                    fh.write(f'  {nm}(argc={pcnt}{slot_s}) // RVA 0x{rva:x}\n')
                else:
                    fh.write(f'  {nm}(argc={pcnt}{slot_s}) // RVA N/A\n')
            fh.write('\n')
    print('dump.cs done (v3, with provenance + parentIndex + fixed argc)')

    targets = ('aim', 'recoil', 'spread', 'wall', 'speed', 'health', 'fire', 'shoot',
               'target', 'player', 'camera', 'weapon', 'damage', 'jump', 'fly', 'teleport')
    with open(os.path.join(OUT, 'targets.txt'), 'w', encoding='utf-8') as fh:
        fh.write(provenance)
        for ti, t in enumerate(types):
            tn = (t['name'] or '').lower()
            img = idx_of_type[ti]
            ptrs = img_ptrs.get(img, [])
            hits = []
            for k in range(t['method_count']):
                mi = t['method_start'] + k
                if mi >= n_meth:
                    break
                nm, _dt, tok, flags, pcnt, slot_v = methods[mi]
                ln = (nm or '').lower()
                if not ln:
                    continue
                if any(x in ln for x in targets) or any(x in tn for x in targets):
                    comp = (tok or 0) & 0xFFFFFF
                    rva = ptrs[comp - 1] if 0 < comp <= len(ptrs) else None
                    if rva:
                        hits.append(f'  {nm}(argc={pcnt}) // RVA 0x{rva:x}')
            if hits:
                fh.write(f'// {images[img]["name"] if img is not None else "?"} :: {t["ns"]}.{t["name"]}\n')
                fh.write('\n'.join(hits) + '\n\n')
    print('targets.txt done')

    with open(os.path.join(OUT, 'stats.json'), 'w') as fh:
        json.dump(dict(
            parser=PARSER_VERSION,
            self_sha256=self_hash(),
            generated_utc=now,
            global_metadata_sha256=meta_hash,
            libil2cpp_so_sha256=so_hash,
            relmap_sha256=relmap_hash,
            methods=n_meth, types=n_type, images=n_img, modules=len(mods),
            ptr_arrays=len(img_ptrs),
        ), fh, indent=1)
    print('stats.json done (with provenance)')


if __name__ == '__main__':
    main()
