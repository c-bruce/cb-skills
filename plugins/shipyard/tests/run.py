"""Run every test that `unittest discover` finds, in parallel. Each free process takes the next test.

The run fails when a test fails, when a file cannot be imported, or when the tests that ran are not exactly the
tests found, for example because a process died."""
import argparse, os, sys, time, unittest
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_DEFAULT_PROCESSES = 8
SKIPPED_MODULE = "unittest.loader.ModuleSkipped."  # the ID prefix of a module that raises SkipTest on import


class Result(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.buffer = True  # show what a test prints only when it fails
        self.ran = []

    def startTest(self, test):
        super().startTest(test)
        self.ran.append(test.id())


def test_ids(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from test_ids(test)
        else:
            yield test.id()


def run_test(test_id):
    """Run one test in a worker process. Return the IDs that ran and the text of each failure."""
    if test_id.startswith(SKIPPED_MODULE):
        return [test_id], []
    result = Result()
    unittest.defaultTestLoader.loadTestsFromName(test_id).run(result)
    failures = [f"{test.id()}\n{text}" for test, text in result.failures + result.errors]
    failures += [f"{test.id()}\nunexpected success" for test in result.unexpectedSuccesses]
    skipped_in_setup = result.skipped and not result.ran  # by setUpClass or setUpModule
    return [test_id] if skipped_in_setup else result.ran, failures


def run_all(found, processes):
    """Run the tests in worker processes, which get this process's sys.path. Return the same as run_test."""
    ran, failures, died = [], [], False
    with ProcessPoolExecutor(processes) as pool:
        for future in as_completed([pool.submit(run_test, test_id) for test_id in found]):
            try:
                test_ran, test_failures = future.result()
            except BrokenProcessPool:
                died = True
                continue
            ran += test_ran
            failures += test_failures
    if died:
        failures.append("a process died before it had run its tests")
    return ran, failures


def main():
    parser = argparse.ArgumentParser(description="Run the tests in parallel.")
    parser.add_argument("folder", nargs="?", default=HERE, help="the folder of the tests (default: this one)")
    parser.add_argument("-j", type=int, default=min(MAX_DEFAULT_PROCESSES, os.cpu_count() or 1), metavar="N",
                        help="the number of processes (default: the CPU count, up to 8)")
    args = parser.parse_args()
    folder, start = os.path.abspath(args.folder), time.time()

    loader = unittest.TestLoader()
    found = list(test_ids(loader.discover(folder)))
    if loader.errors:
        sys.exit("\n".join(loader.errors))
    if not found:
        sys.exit(f"no tests found in {folder}")

    ran, failures = run_all(found, args.j)
    failures += [f"{test_id}\ndid not run" for test_id in (Counter(found) - Counter(ran)).elements()]
    failures += [f"{test_id}\nran, but was not expected to" for test_id in (Counter(ran) - Counter(found)).elements()]
    for failure in failures:
        print(f"FAIL: {failure}\n", file=sys.stderr)
    print(f"Ran {len(ran)} of {len(found)} tests in {time.time() - start:.1f}s: {'FAILED' if failures else 'OK'}")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
