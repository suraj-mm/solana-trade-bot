import os
import re

def purge_mocks():
    search_path = r'c:\Users\harish\OneDrive\Apps\SOLANA TRADE bot\intelligence\cognitive'
    
    for root, dirs, files in os.walk(search_path):
        for f in files:
            if f.startswith('level_') and f.endswith('.py'):
                filepath = os.path.join(root, f)
                with open(filepath, 'r', encoding='utf-8') as file:
                    content = file.read()
                
                # Replace the entire return dict block with a NotImplementedError
                pattern = r"return\s*\{[^}]+\}"
                replacement = 'raise NotImplementedError("Mathematical Model Not Implemented - Mock Values Rejected (Phase 2 Mandate)")'
                
                new_content, count = re.subn(pattern, replacement, content)
                
                if count > 0:
                    with open(filepath, 'w', encoding='utf-8') as file:
                        file.write(new_content)
                    print(f"Purged mock values in {f}")

if __name__ == '__main__':
    purge_mocks()
