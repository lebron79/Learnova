"""Quick test to verify the LaTeX escape fix works."""
import json
import sys
sys.path.insert(0, ".")

from app.services.study_generator import _fix_raw_json_latex, _fix_parsed_latex

# Simulate what qwen2.5:7b outputs — single-escaped LaTeX commands in JSON
raw_json = r'{"back": "The formula is $\frac{a}{b}$ and $\theta$ and $\bar{x}$ and $\text{hello}$ and $\rho$", "math_content": ["\\frac{a}{b}", "\\theta"]}'

print("=== INPUT (raw JSON from LLM) ===")
print(raw_json)
print()

# Step 1: Before any fix — shows the corruption
try:
    broken = json.loads(raw_json)
    print("=== BROKEN (direct json.loads) ===")
    print("back:", repr(broken["back"]))
    print()
except json.JSONDecodeError as e:
    print(f"JSON parse failed: {e}")
    print()

# Step 2: Apply pre-parse fix
fixed_raw = _fix_raw_json_latex(raw_json)
print("=== AFTER _fix_raw_json_latex ===")
print(fixed_raw)
print()

# Step 3: Parse and apply post-parse fix
result = json.loads(fixed_raw)
result = _fix_parsed_latex(result)
print("=== FINAL RESULT ===")
print("back:", result["back"])
print("math:", result["math_content"])
print()

# Verify the key patterns are correct
back = result["back"]
assert "\\frac" in back, f"\\frac not found in: {back}"
assert "\\theta" in back, f"\\theta not found in: {back}"
assert "\\bar" in back, f"\\bar not found in: {back}"
assert "\\text" in back, f"\\text not found in: {back}"
assert "\\rho" in back, f"\\rho not found in: {back}"
print("ALL ASSERTIONS PASSED!")
