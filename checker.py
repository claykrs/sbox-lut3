"""Shared helpers: run the DRUP checker (rupcheck) and solve a CNF with a checked refutation."""
import os, subprocess, threading, time
from pysat.formula import CNF
from pysat.solvers import Solver

CHECKER = os.path.abspath(os.path.join('rupcheck', 'target', 'release', 'rupcheck' + ('.exe' if os.name == 'nt' else '')))


def refute(clauses, path, timeout):
    """Solve clauses; if UNSAT, write <path>.cnf/.drat and check the proof with rupcheck.
    Returns a result dict with 'verified' True only for a checked refutation."""
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    CNF(from_clauses=clauses).to_file(path + '.cnf')
    t0 = time.time()
    with Solver(name='cadical195', bootstrap_with=clauses, with_proof=True) as s:
        timer = threading.Timer(timeout, s.interrupt)
        timer.start()
        res = s.solve_limited(expect_interrupt=True)
        timer.cancel()
        if res is not False:
            return {'verified': False, 'solver': 'TIMEOUT' if res is None else 'SAT'}
        with open(path + '.drat', 'w') as f:
            f.write('\n'.join(s.get_proof()) + '\n')
    secs = time.time() - t0
    out = subprocess.run([CHECKER, path + '.cnf', path + '.drat'], capture_output=True, text=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))  # no console window per proof
    if out.returncode == 0:
        os.remove(path + '.drat')  # large, and reproducible from the .cnf
    return {'verified': out.returncode == 0, 'solve_s': round(secs, 1), 'check': out.stdout.strip()[:200]}
