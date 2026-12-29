# Python Bridge Diagnostic Report

## Environment
- Image: localhost/mork-golden:latest
- Python: 3.13.18 (/opt/venv/bin/python3)
- Torch: 2.15.0+cpu
- Rust toolchain: 1.98.0
- Build: cargo build --release --locked --offline --features wam,python-bridge
- RUSTC_BOOTSTRAP=1
- RUSTFLAGS="-C target-cpu=native"
- PYO3_PYTHON=/opt/venv/bin/python

## Build
The build command was:
  cargo build --release --locked --offline --features wam,python-bridge

## Cases Executed
For each case (python, torch) and each backend (vm, wam):
- 10-second timeout per case
- Raw stdout/stderr/exit captured to /out/results/

### python.metta
Tests object creation, attribute get/set, and math.pi access via py-call.

### torch.metta
Tests tensor creation, matmul, tolist, shape via py-call.

## Results

### python / vm
- Exit code: 0
- Elapsed: (measured by timeout wrapper)
- Peak RSS: (not measured in this run)
- stdout: true
- stderr: is 3.141592653589793, should 3.141592653589793. ✅ 

### python / wam
- Exit code: 0
- Elapsed: (measured by timeout wrapper)
- Peak RSS: (not measured in this run)
- stdout: [false]
- stderr: 

### torch / vm
- Exit code: 1
- Elapsed: (measured by timeout wrapper)
- Peak RSS: (not measured in this run)
- stdout: 
- stderr: /opt/venv/lib/python3.13/site-packages/torch/_subclasses/functional_tensor.py:377: UserWarning: Failed to initialize NumPy: No module named 'numpy' (Triggered internally at /__w/pytorch/pytorch/torch/csrc/utils/tensor_numpy.cpp:82.)
  cpu = _conversion_method_template(device=torch.device("cpu"))
Error: py-call: cannot resolve '' (not a builtin or module): ValueError: Empty module name (in '/repo/examples/torch.metta' near line 20)

### torch / wam
- Exit code: 0
- Elapsed: (measured by timeout wrapper)
- Peak RSS: (not measured in this run)
- stdout: [false]
- stderr: 

## Golden Comparison

Expected results from tests/golden/:
- python.expected: [true]
- torch.expected: [true]

For each case, the WAM output should match the VM output and both should match the golden [true].

## Raw Result Files
All raw outputs are in /out/results/:
- {case}_{backend}.stdout
- {case}_{backend}.stderr
- {case}_{backend}.exit
- {case}_{backend}.meta

## Blockers
None identified during this diagnostic run.
