const fs = require('fs');
const path = "C:/Users/DELL/.gemini/antigravity/scratch/enterprise-data-to-deck/frontend/src/app/page.tsx";
let code = fs.readFileSync(path, 'utf8');

const getTag = (name) => {
  const start = code.indexOf("<" + name);
  if (start === -1) return "// " + name + " not found";
  let end = start;
  let openTags = 0;
  for (let i = start; i < code.length; i++) {
    if (code.substring(i, i + name.length + 1) === "<" + name) {
      openTags++;
    } else if (code.substring(i, i + 2) === "/>") {
      openTags--;
      if (openTags === 0) {
        end = i + 2;
        break;
      }
    } else if (code.substring(i, i + name.length + 3) === "</" + name + ">") {
      openTags--;
      if (openTags === 0) {
        end = i + name.length + 3;
        break;
      }
    }
  }
  return code.substring(start, end);
};

console.log(getTag('DecksHubView'));
console.log("=====================");
console.log(getTag('DeckWorkspaceView'));
console.log("=====================");
console.log(getTag('SharedSuiteSyncView'));
console.log("=====================");
console.log(getTag('ByokVaultView'));
console.log("=====================");
console.log(getTag('AuthModal'));
