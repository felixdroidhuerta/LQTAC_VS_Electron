'use strict';

// Localiza el Python portable y repara los entornos virtuales copiados desde otro equipo.
// Un venv guarda en pyvenv.cfg la ruta absoluta del Python con el que se creó; si el
// portable se mueve a otra carpeta o a otro usuario, Scripts\python.exe termina con
// "No Python at ..." (código 1). Aquí se reapunta al Python incluido de la misma versión.

const fs = require('node:fs');
const path = require('node:path');

function readConfig(file) {
  const values = {};
  for (const line of fs.readFileSync(file, 'utf8').split(/\r?\n/)) {
    const match = line.match(/^\s*([^=]+?)\s*=\s*(.*?)\s*$/);
    if (match) values[match[1].toLowerCase()] = match[2];
  }
  return values;
}

function relocateVenv(sourceRoot, venvDir) {
  const configFile = path.join(venvDir, 'pyvenv.cfg');
  if (!fs.existsSync(configFile)) return;
  const config = readConfig(configFile);
  const [major, minor] = String(config.version || config.version_info || '').split('.');
  if (!major || !minor) return;
  const home = path.join(sourceRoot, 'tools', 'python', `Python${major}${minor}`);
  const executable = path.join(home, 'python.exe');
  if (!fs.existsSync(executable)) return;
  if (config.home && path.resolve(config.home).toLowerCase() === path.resolve(home).toLowerCase()) return;
  const original = fs.readFileSync(configFile, 'utf8');
  const updated = original
    .replace(/^(\s*home\s*=).*$/m, `$1 ${home}`)
    .replace(/^(\s*executable\s*=).*$/m, `$1 ${executable}`)
    .replace(/^(\s*command\s*=).*$/m, `$1 ${executable} -m venv ${venvDir}`);
  try {
    fs.writeFileSync(configFile, updated);
  } catch (error) {
    console.warn(`No se pudo reparar ${configFile}: ${error.message}`);
  }
}

function relocateVenvs(sourceRoot) {
  const runtimeRoot = path.join(sourceRoot, 'runtime');
  let entries = [];
  try { entries = fs.readdirSync(runtimeRoot, { withFileTypes: true }); } catch (_) { return; }
  for (const entry of entries) {
    if (entry.isDirectory() && entry.name.startsWith('.venv')) relocateVenv(sourceRoot, path.join(runtimeRoot, entry.name));
  }
}

function venvUsable(venvDir) {
  const configFile = path.join(venvDir, 'pyvenv.cfg');
  if (!fs.existsSync(configFile)) return true;
  const { home } = readConfig(configFile);
  return Boolean(home) && fs.existsSync(path.join(home, 'python.exe'));
}

function pythonExecutable(sourceRoot) {
  relocateVenvs(sourceRoot);
  const venvDir = path.join(sourceRoot, 'runtime', '.venv');
  const candidates = [
    venvUsable(path.join(sourceRoot, 'runtime', '.venv_light')) ? path.join(sourceRoot, 'runtime', '.venv_light', 'Scripts', 'python.exe') : null,
    venvUsable(venvDir) ? path.join(venvDir, 'Scripts', 'python.exe') : null,
    path.join(sourceRoot, 'tools', 'python', 'Python311', 'python.exe'),
    path.join(sourceRoot, 'tools', 'python', 'Python312', 'python.exe')
  ].filter(Boolean);
  const executable = candidates.find(candidate => fs.existsSync(candidate));
  if (!executable) throw new Error(`No se encuentra el runtime Python portable. Carpeta buscada: ${sourceRoot}`);
  return executable;
}

module.exports = { pythonExecutable, relocateVenvs };
