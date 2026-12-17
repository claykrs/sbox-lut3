"""DES S-boxes in this repo's convention, and the LOP3 circuits from hashcat that are the starting point.

  python des.py      # writes data/des_sboxes.csv; checks every circuit in data/des_circuits.jsonl

Convention (as for the 4-bit S-boxes): S[x] for x in 0..63, input bit i of x is DES input b(i+1), output bit j
of S[x] is DES output bit j+1 counted from the most significant. So S1 here is not the FIPS 46-3 table read
row by row: row = 2*b1 + b6, column = b2b3b4b5, and the 4-bit value is bit-reversed.
"""
import json

FIPS = [  # FIPS 46-3, rows 0-3 concatenated
    [14,4,13,1,2,15,11,8,3,10,6,12,5,9,0,7, 0,15,7,4,14,2,13,1,10,6,12,11,9,5,3,8, 4,1,14,8,13,6,2,11,15,12,9,7,3,10,5,0, 15,12,8,2,4,9,1,7,5,11,3,14,10,0,6,13],
    [15,1,8,14,6,11,3,4,9,7,2,13,12,0,5,10, 3,13,4,7,15,2,8,14,12,0,1,10,6,9,11,5, 0,14,7,11,10,4,13,1,5,8,12,6,9,3,2,15, 13,8,10,1,3,15,4,2,11,6,7,12,0,5,14,9],
    [10,0,9,14,6,3,15,5,1,13,12,7,11,4,2,8, 13,7,0,9,3,4,6,10,2,8,5,14,12,11,15,1, 13,6,4,9,8,15,3,0,11,1,2,12,5,10,14,7, 1,10,13,0,6,9,8,7,4,15,14,3,11,5,2,12],
    [7,13,14,3,0,6,9,10,1,2,8,5,11,12,4,15, 13,8,11,5,6,15,0,3,4,7,2,12,1,10,14,9, 10,6,9,0,12,11,7,13,15,1,3,14,5,2,8,4, 3,15,0,6,10,1,13,8,9,4,5,11,12,7,2,14],
    [2,12,4,1,7,10,11,6,8,5,3,15,13,0,14,9, 14,11,2,12,4,7,13,1,5,0,15,10,3,9,8,6, 4,2,1,11,10,13,7,8,15,9,12,5,6,3,0,14, 11,8,12,7,1,14,2,13,6,15,0,9,10,4,5,3],
    [12,1,10,15,9,2,6,8,0,13,3,4,14,7,5,11, 10,15,4,2,7,12,9,5,6,1,13,14,0,11,3,8, 9,14,15,5,2,8,12,3,7,0,4,10,1,13,11,6, 4,3,2,12,9,5,15,10,11,14,1,7,6,0,8,13],
    [4,11,2,14,15,0,8,13,3,12,9,7,5,10,6,1, 13,0,11,7,4,9,1,10,14,3,5,12,2,15,8,6, 1,4,11,13,12,3,7,14,10,15,6,8,0,5,9,2, 6,11,13,8,1,4,10,7,9,5,0,15,14,2,3,12],
    [13,2,8,4,6,15,11,1,10,9,3,14,5,0,12,7, 1,15,13,8,10,3,7,4,12,5,6,11,0,14,9,2, 7,11,4,1,9,12,14,2,0,6,10,13,15,3,5,8, 2,1,14,7,4,10,8,13,15,12,9,0,3,5,6,11],
]


def sbox(s):
    """DES S-box s (0-7) as a 64-entry table in this repo's convention."""
    out = []
    for x in range(64):
        b = [x >> i & 1 for i in range(6)]
        v = FIPS[s][16 * (2 * b[0] + b[5]) + 8 * b[1] + 4 * b[2] + 2 * b[3] + b[4]]
        out.append(sum((v >> (3 - j) & 1) << j for j in range(4)))
    return out


SBOXES = {f'DES_S{s + 1}': sbox(s) for s in range(8)}

if __name__ == '__main__':
    import lut3
    for rows in FIPS:
        assert all(sorted(rows[16 * r:16 * r + 16]) == list(range(16)) for r in range(4))
    with open('data/des_sboxes.csv', 'w', newline='\n') as f:
        f.write('name,sbox\n')
        for name, S in SBOXES.items():
            f.write(f"{name},{','.join('%x' % v for v in S)}\n")
    bad = 0
    for l in open('data/des_circuits.jsonl'):
        r = json.loads(l)
        if not lut3.check(r['circuit'], lut3.columns(SBOXES[r['name']], 6, 4)):
            print('wrong circuit:', r['name'], r['source']); bad += 1
    print('all circuits correct' if not bad else f'{bad} wrong')
    raise SystemExit(1 if bad else 0)
