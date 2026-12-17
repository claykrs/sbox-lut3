//! Forward DRUP checker: rupcheck <formula.cnf> <proof.drat>
//! Every added lemma must follow from the clauses so far by unit propagation (RUP), and the proof
//! must end in a top-level conflict. Deletions are applied (a lemma checked against fewer clauses is still implied,
//! and top-level assignments a deleted clause produced stay: they were implied when made); a deletion that names
//! no live clause is ignored. Both choices are sound.
//! Lemmas that need RAT are rejected, so a pass means the formula is unsatisfiable.
//! Exit code 0 = refutation verified, 1 = proof rejected.
use std::collections::HashMap;
use std::fs;

struct Db {
    lits: Vec<i32>,           // clause arena
    start: Vec<usize>,        // clause i = lits[start[i]..start[i+1]]
    watch: Vec<Vec<usize>>,   // watch[code(l)] = clauses watching literal l
    val: Vec<i8>,             // by var: 0 unassigned, 1 true, -1 false
    trail: Vec<i32>,
    qhead: usize,
    dead: Vec<bool>,                  // by clause id
    ids: HashMap<u64, Vec<usize>>,    // hash of the sorted clause -> live clause ids
}

fn key(c: &[i32]) -> (u64, Vec<i32>) {
    let mut s = c.to_vec();
    s.sort_unstable();
    s.dedup();
    let mut h: u64 = 0xcbf29ce484222325;
    for &l in &s { h = (h ^ (l as u32 as u64)).wrapping_mul(0x100000001b3); }
    (h, s)
}

fn code(l: i32) -> usize { (l.unsigned_abs() as usize) * 2 + (l < 0) as usize }

impl Db {
    fn value(&self, l: i32) -> i8 { let v = self.val[l.unsigned_abs() as usize]; if l < 0 { -v } else { v } }
    fn assign(&mut self, l: i32) { self.val[l.unsigned_abs() as usize] = if l < 0 { -1 } else { 1 }; self.trail.push(l); }
    fn grow(&mut self, l: i32) {
        let v = l.unsigned_abs() as usize;
        if v >= self.val.len() { self.val.resize(v + 1, 0); self.watch.resize(2 * v + 2, Vec::new()); }
    }
    /// Add clause; returns false if it causes an immediate top-level conflict.
    fn add(&mut self, c: &[i32]) -> bool {
        for &l in c { self.grow(l); }
        // move non-false literals to the front so watches are valid at top level
        let mut c: Vec<i32> = c.to_vec();
        c.sort_by_key(|&l| match self.value(l) { 1 => 0, 0 => 1, _ => 2 });
        if c.is_empty() || self.value(c[0]) == -1 { return false; }
        if c.len() == 1 || self.value(c[1]) == -1 {
            if self.value(c[0]) == 0 { self.assign(c[0]); }
            if c.len() == 1 { return true; }
        }
        let id = self.start.len() - 1;
        self.ids.entry(key(&c).0).or_default().push(id);
        self.dead.push(false);
        self.lits.extend_from_slice(&c);
        self.start.push(self.lits.len());
        self.watch[code(-c[0])].push(id);
        self.watch[code(-c[1])].push(id);
        true
    }
    /// Unit propagation from qhead; returns true on conflict.
    fn propagate(&mut self) -> bool {
        while self.qhead < self.trail.len() {
            let l = self.trail[self.qhead];
            self.qhead += 1;
            // clauses watching -l became false on that literal: watch list indexed by code(l)
            let mut ws = std::mem::take(&mut self.watch[code(l)]);
            let mut i = 0;
            let mut conflict = false;
            while i < ws.len() {
                let cid = ws[i];
                if self.dead[cid] { ws.swap_remove(i); continue; }
                let (s, e) = (self.start[cid], self.start[cid + 1]);
                if self.lits[s] == -l { self.lits.swap(s, s + 1); }
                let other = self.lits[s];
                if self.value(other) == 1 { i += 1; continue; }
                let mut moved = false;
                for k in s + 2..e {
                    if self.value(self.lits[k]) != -1 {
                        self.lits.swap(s + 1, k);
                        let nl = self.lits[s + 1];
                        self.watch[code(-nl)].push(cid);
                        ws.swap_remove(i);
                        moved = true;
                        break;
                    }
                }
                if moved { continue; }
                if self.value(other) == -1 { conflict = true; break; }
                self.assign(other);
                i += 1;
            }
            let rest = std::mem::take(&mut self.watch[code(l)]);
            ws.extend(rest);
            self.watch[code(l)] = ws;
            if conflict { return true; }
        }
        false
    }
    fn backtrack(&mut self, n: usize) {
        while self.trail.len() > n { let l = self.trail.pop().unwrap(); self.val[l.unsigned_abs() as usize] = 0; }
        self.qhead = n;
    }
}

fn clauses(text: &str, proof: bool) -> Vec<(bool, Vec<i32>)> {
    let mut out = Vec::new();
    let mut cur = Vec::new();
    let mut del = false;
    for line in text.lines() {
        let t = line.trim();
        if t.is_empty() || t.starts_with('c') || t.starts_with('p') { continue; }
        for tok in t.split_whitespace() {
            if proof && tok == "d" { del = true; continue; }
            let x: i32 = tok.parse().expect("bad literal");
            if x == 0 { out.push((del, std::mem::take(&mut cur))); del = false; } else { cur.push(x); }
        }
    }
    out
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let f = clauses(&fs::read_to_string(&a[1]).expect("read cnf"), false);
    let p = clauses(&fs::read_to_string(&a[2]).expect("read proof"), true);
    let mut db = Db { lits: vec![], start: vec![0], watch: vec![], val: vec![0], trail: vec![], qhead: 0,
                      dead: vec![], ids: HashMap::new() };
    let mut done = false;
    for (_, c) in &f { if !db.add(c) || db.propagate() { done = true; break; } }
    let (mut checked, mut deleted, mut ignored) = (0usize, 0usize, 0usize);
    if !done {
        for (del, c) in &p {
            if *del {
                let (h, s) = key(c);
                let hit = db.ids.get(&h).and_then(|v| v.iter().position(|&id| {
                    let (a, b) = (db.start[id], db.start[id + 1]);
                    key(&db.lits[a..b]).1 == s
                }));
                match hit {
                    Some(pos) => { let id = db.ids.get_mut(&h).unwrap().swap_remove(pos); db.dead[id] = true; deleted += 1; }
                    None => ignored += 1,
                }
                continue;
            }
            for &l in c { db.grow(l); }
            let n = db.trail.len();
            let mut ok = c.iter().any(|&l| db.value(l) == 1);
            if !ok {
                for &l in c { if db.value(l) == 0 { db.assign(-l); } }
                ok = db.propagate();
                db.backtrack(n);
            }
            if !ok { println!("REJECTED: lemma {} is not RUP: {:?}", checked + 1, c); std::process::exit(1); }
            checked += 1;
            if !db.add(c) || db.propagate() { done = true; break; }
        }
    }
    if done {
        println!("VERIFIED: unsatisfiable ({} clauses, {} lemmas checked, {} deletions applied, {} ignored)", f.len(), checked, deleted, ignored);
    } else {
        println!("REJECTED: proof ends without a conflict");
        std::process::exit(1);
    }
}
