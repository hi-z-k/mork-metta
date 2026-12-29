# 09: install hand-built WAM code for a MeTTa function

**What to build:** Fork module src/metta/ with install.rs: append a Vec<Instruction> for f/1 to machine.code, set code_dir, call it from a public Machine method. Test: code for (= (f) 1) runs and gives result 1.

**Blocked by:** 02

**Status:** resolved
