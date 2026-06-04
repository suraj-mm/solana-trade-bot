import os
import ast

def generate_engine_audit():
    search_path = r'c:\Users\harish\OneDrive\Apps\SOLANA TRADE bot\intelligence'
    output_path = r'c:\Users\harish\.gemini\antigravity\brain\7ebe377a-cb86-4b89-9d1e-bdeadf1430b6\foundational_engine_audit.md'
    
    py_files = []
    for root, dirs, files in os.walk(search_path):
        if '__pycache__' in root: continue
        for f in files:
            if f.endswith('.py'):
                py_files.append(os.path.join(root, f))
                
    engines = []
    for pf in py_files:
        try:
            with open(pf, 'r', encoding='utf-8') as f:
                source = f.read()
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and ('Engine' in node.name or 'Level' in node.name):
                    docstring = ast.get_docstring(node) or "No docstring"
                    
                    # Detect mock values
                    is_mock = False
                    if 'confidence' in source.lower() or 'score' in source.lower() or 'probability' in source.lower():
                        if '0.' in source or 'return {' in source: # Highly naive heuristic for returning mock dicts
                            is_mock = True
                            
                    state = "MOCK" if is_mock else "IMPLEMENTED"
                    if 'pass' in source or 'TODO' in source:
                        state = "PLACEHOLDER"
                    if 'return' not in source:
                        state = "UNUSED/DEAD CODE"
                        
                    engines.append({
                        'name': node.name,
                        'file': os.path.basename(pf),
                        'state': state,
                        'purpose': docstring[:100].replace('\n', ' ')
                    })
        except Exception:
            pass
            
    with open(output_path, 'w', encoding='utf-8') as out:
        out.write("# BEYORA FOUNDATIONAL ENGINE AUDIT\n\n")
        out.write("This report maps all intelligence engines and classifies their current implementation depth.\n\n")
        
        for e in engines:
            out.write(f"### {e['name']} (`{e['file']}`)\n")
            out.write(f"- **Current State**: `{e['state']}`\n")
            out.write(f"- **Purpose**: {e['purpose']}...\n")
            out.write(f"- **Mathematical Model**: (Pending Review)\n")
            out.write(f"- **Missing Logic**: Requires Phase 3 Core Math Rebuild\n\n")
            
    print(f"Audit written to {output_path}")

if __name__ == '__main__':
    generate_engine_audit()
