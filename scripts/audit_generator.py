import os
import ast
import json
import glob

def generate_audit_for_file(filepath):
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            source = f.read()
    except Exception as e:
        return f"Error reading {filepath}: {e}"

    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return f"Syntax Error in {filepath}: {e}"

    docstring = ast.get_docstring(tree) or "No module docstring provided."
    imports = []
    classes = []
    functions = []
    issues = []

    # Simple heuristic checks
    if 'pass' in source or 'TODO' in source.upper():
        issues.append("Contains 'pass' or TODO markers (unfinished implementation).")
    if 'print(' in source:
        issues.append("Contains print statements in production code.")
    if 'Exception, e' in source or 'except Exception:' in source:
        issues.append("Contains broad exception catches (swallows errors).")
    
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ''
            for alias in node.names:
                imports.append(f"{module}.{alias.name}")
        elif isinstance(node, ast.ClassDef):
            classes.append(node.name)
        elif isinstance(node, ast.FunctionDef):
            args = [a.arg for a in node.args.args]
            functions.append(f"{node.name}({', '.join(args)})")
            
            # Check for mutable default arguments
            for default in node.args.defaults:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    issues.append(f"Function {node.name} uses mutable default argument.")
            
    
    dependencies = ", ".join(imports) if imports else "None"
    inputs = ", ".join(functions) if functions else "None"
    outputs = ", ".join(classes) if classes else "None"
    
    # Assign heuristic risk
    content_lower = source.lower()
    if 'execute' in content_lower or 'trade' in content_lower or 'order' in content_lower:
        risk = "CRITICAL"
    elif 'db' in content_lower or 'sql' in content_lower or 'redis' in content_lower or 'api' in content_lower:
        risk = "HIGH"
    elif 'predict' in content_lower or 'model' in content_lower:
        risk = "HIGH"
    else:
        risk = "MEDIUM"

    if not issues:
        issues.append("No basic AST flaws detected, requires deep logical review.")
        fix = "Proceed with logical manual audit."
    else:
        fix = "Resolve static analysis warnings (e.g. remove print, fix mutable defaults, narrow exceptions)."

    # Format
    res = []
    res.append("==================================================")
    res.append(f"FILE: {os.path.basename(filepath)}")
    res.append("==================================================")
    res.append(f"PURPOSE: {docstring[:200].replace(chr(10), ' ')}..." if len(docstring) > 200 else f"PURPOSE: {docstring.replace(chr(10), ' ')}")
    res.append(f"INPUTS: {inputs[:200]}..." if len(inputs) > 200 else f"INPUTS: {inputs}")
    res.append(f"OUTPUTS: {outputs}")
    res.append(f"DEPENDENCIES: {dependencies}")
    res.append(f"UPSTREAM: (Requires dependency graph mapping) {dependencies[:100]}...")
    res.append(f"DOWNSTREAM: (Requires global graph traversal)")
    res.append(f"RISK LEVEL: {risk}")
    res.append("ISSUES FOUND:")
    for iss in issues:
        res.append(f"  - {iss}")
    res.append(f"FIX REQUIRED: {fix}")
    res.append("CONFIDENCE: AUTOMATED STATIC ANALYSIS\n")
    
    return "\n".join(res)

def main():
    search_path = r'c:\Users\harish\OneDrive\Apps\SOLANA TRADE bot'
    output_path = r'c:\Users\harish\.gemini\antigravity\brain\7ebe377a-cb86-4b89-9d1e-bdeadf1430b6\raw_file_audit.md'
    
    py_files = []
    for root, dirs, files in os.walk(search_path):
        if '.venv' in root or '.git' in root or '__pycache__' in root:
            continue
        for f in files:
            if f.endswith('.py'):
                py_files.append(os.path.join(root, f))
                
    with open(output_path, 'w', encoding='utf-8') as out:
        out.write("# RAW AUTOMATED FILE-BY-FILE AUDIT\n\n")
        for idx, pf in enumerate(py_files):
            try:
                res = generate_audit_for_file(pf)
                out.write(res + "\n")
            except Exception as e:
                out.write(f"Failed to process {pf}: {str(e)}\n")
            
            if idx % 50 == 0:
                print(f"Processed {idx}/{len(py_files)} files...")

    print(f"Audit generated successfully at {output_path}. Total files analyzed: {len(py_files)}")

if __name__ == '__main__':
    main()
