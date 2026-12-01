import http from 'node:http';
import type { IncomingMessage, ServerResponse } from 'node:http';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawn } from 'node:child_process';

const ROOT_DIR = path.dirname(fileURLToPath(import.meta.url));
const PORT = Number.parseInt(process.env.PORT ?? '3000', 10) || 3000;
const PYTHON_SCRIPT = path.join(ROOT_DIR, 'tournament_bracket.py');
const MAX_BODY_BYTES = 5 * 1024 * 1024;

const MIME_TYPES: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.csv': 'text/csv; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif': 'image/gif',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
  '.webp': 'image/webp',
};

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function sendJson(res: ServerResponse, statusCode: number, payload: unknown): void {
  res.writeHead(statusCode, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(JSON.stringify(payload));
}

function readRequestBody(req: IncomingMessage): Promise<string> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    let totalBytes = 0;

    req.on('data', (chunk: Buffer) => {
      totalBytes += chunk.length;
      if (totalBytes > MAX_BODY_BYTES) {
        req.destroy();
        reject(new Error('Request payload too large'));
        return;
      }
      chunks.push(chunk);
    });

    req.on('end', () => {
      resolve(Buffer.concat(chunks).toString('utf-8'));
    });

    req.on('error', (err) => {
      reject(err);
    });
  });
}

interface PythonResult {
  code: number | null;
  stdout: string;
  stderr: string;
}

interface PythonCommand {
  bin: string;
  prefixArgs: string[];
}

function runPythonOnce(cmd: PythonCommand, args: string[], stdinText?: string): Promise<PythonResult> {
  return new Promise((resolve, reject) => {
    const child = spawn(cmd.bin, [...cmd.prefixArgs, PYTHON_SCRIPT, ...args], {
      cwd: ROOT_DIR,
      env: { ...process.env, PYTHONIOENCODING: 'utf-8' },
      stdio: ['pipe', 'pipe', 'pipe'],
    });

    const stdoutChunks: Buffer[] = [];
    const stderrChunks: Buffer[] = [];

    child.stdout.on('data', (chunk: Buffer) => stdoutChunks.push(chunk));
    child.stderr.on('data', (chunk: Buffer) => stderrChunks.push(chunk));

    child.on('error', (err) => {
      reject(err);
    });

    child.on('close', (code) => {
      resolve({
        code,
        stdout: Buffer.concat(stdoutChunks).toString('utf-8'),
        stderr: Buffer.concat(stderrChunks).toString('utf-8'),
      });
    });

    if (stdinText !== undefined) {
      child.stdin.write(stdinText, 'utf-8');
    }
    child.stdin.end();
  });
}

async function getWindowsPythonCommands(): Promise<PythonCommand[]> {
  const cmds: PythonCommand[] = [
    { bin: 'python', prefixArgs: [] },
    { bin: 'py', prefixArgs: ['-3'] },
  ];

  const baseDirs: string[] = [];
  if (process.env.LOCALAPPDATA) {
    baseDirs.push(path.join(process.env.LOCALAPPDATA, 'Programs', 'Python'));
  }
  baseDirs.push('C:\\', 'C:\\Program Files');

  for (const dir of baseDirs) {
    try {
      const entries = await fs.readdir(dir, { withFileTypes: true });
      for (const entry of entries) {
        if (entry.isDirectory() && /^Python3/i.test(entry.name)) {
          cmds.push({ bin: path.join(dir, entry.name, 'python.exe'), prefixArgs: [] });
        }
      }
    } catch {
      continue;
    }
  }

  return cmds;
}

async function runPython(args: string[], stdinText?: string): Promise<PythonResult> {
  const candidates: PythonCommand[] = process.env.PYTHON_BIN
    ? [{ bin: process.env.PYTHON_BIN, prefixArgs: [] }]
    : process.platform === 'win32'
      ? await getWindowsPythonCommands()
      : [{ bin: 'python', prefixArgs: [] }, { bin: 'python3', prefixArgs: [] }];

  let lastError: unknown = null;

  for (const cmd of candidates) {
    try {
      return await runPythonOnce(cmd, args, stdinText);
    } catch (err) {
      lastError = err;
      const code = (err as NodeJS.ErrnoException).code;
      if (code !== 'ENOENT') {
        throw err;
      }
    }
  }

  throw lastError ?? new Error('Python 3 executable not found');
}

function parseIntParam(value: string | null, fallback = 0): number {
  if (value === null) {
    return fallback;
  }
  const parsed = Number.parseInt(value, 10);
  return Number.isFinite(parsed) ? parsed : fallback;
}

async function handleApi(req: IncomingMessage, res: ServerResponse, url: URL): Promise<void> {
  const action = url.searchParams.get('action') ?? 'init';

  try {
    if (action === 'export') {
      const result = await runPython(['export']);
      if (result.code !== 0 && !result.stdout) {
        sendJson(res, 500, {
          info_html: '<b>Error exporting CSV</b>',
          bracket_html: `<pre>${escapeHtml(result.stderr)}</pre>`,
        });
        return;
      }
      res.writeHead(200, {
        'Content-Type': 'text/csv; charset=utf-8',
        'Content-Disposition': 'attachment; filename="tournament_participants.csv"',
      });
      res.end(result.stdout);
      return;
    }

    if (action === 'import') {
      const body = await readRequestBody(req);
      const result = await runPython(['import'], body);
      if (result.stdout.trim()) {
        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(result.stdout);
      } else {
        sendJson(res, 500, {
          info_html: `<b>Import failed (Exit ${result.code ?? 'unknown'})</b>`,
          bracket_html: `<pre>${escapeHtml(result.stderr)}</pre>`,
        });
      }
      return;
    }

    if (action === 'win') {
      const r = parseIntParam(url.searchParams.get('r'), 0);
      const m = parseIntParam(url.searchParams.get('m'), 0);
      const id = parseIntParam(url.searchParams.get('id'), 0);
      const result = await runPython(['win', String(r), String(m), String(id)]);
      if (result.stdout.trim()) {
        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(result.stdout);
      } else {
        sendJson(res, 500, {
          info_html: '<b>Error executing win</b>',
          bracket_html: `<pre>${escapeHtml(result.stderr)}</pre>`,
        });
      }
      return;
    }

    if (action === 'search') {
      const q = (url.searchParams.get('q') ?? '').slice(0, 200);
      const result = await runPython(['search'], q);
      if (result.stdout.trim()) {
        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(result.stdout);
      } else {
        sendJson(res, 500, {
          ok: false,
          error: result.stderr || 'Error executing search',
        });
      }
      return;
    }

    const result = await runPython(['init']);
    if (result.stdout.trim()) {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(result.stdout);
    } else {
      sendJson(res, 500, {
        info_html: '<b>Error executing init</b>',
        bracket_html: `<pre>${escapeHtml(result.stderr)}</pre>`,
      });
    }
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    sendJson(res, 500, {
      info_html: `<b>Server Error:</b> ${escapeHtml(message)}`,
      bracket_html: '',
    });
  }
}

async function handleStatic(res: ServerResponse, pathname: string): Promise<void> {
  const relativePath = pathname === '/' ? 'index.html' : pathname.replace(/^\/+/, '');
  const resolvedPath = path.resolve(ROOT_DIR, relativePath);

  if (resolvedPath !== ROOT_DIR && !resolvedPath.startsWith(ROOT_DIR + path.sep)) {
    res.writeHead(403, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('Forbidden');
    return;
  }

  const allowedStaticFiles = new Set(['index.html', 'style.css', 'app.js']);
  const isPublicAsset =
    relativePath.startsWith('public/') || relativePath.startsWith('assets/');

  let targetPath = resolvedPath;
  if (!allowedStaticFiles.has(relativePath) && !isPublicAsset) {
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('Not Found');
    return;
  }

  if (relativePath.startsWith('assets/')) {
    targetPath = path.resolve(ROOT_DIR, 'public', relativePath);
  }

  try {
    const stat = await fs.stat(targetPath);
    if (!stat.isFile()) {
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end('Not Found');
      return;
    }

    const ext = path.extname(targetPath).toLowerCase();
    const contentType = MIME_TYPES[ext] ?? 'application/octet-stream';
    const content = await fs.readFile(targetPath);
    res.writeHead(200, { 'Content-Type': contentType });
    res.end(content);
  } catch {
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('Not Found');
  }
}

const server = http.createServer((req, res) => {
  const host = req.headers.host ?? `localhost:${PORT}`;
  const url = new URL(req.url ?? '/', `http://${host}`);

  if (url.pathname === '/api.php' || url.pathname === '/api') {
    void handleApi(req, res, url);
    return;
  }

  void handleStatic(res, url.pathname);
});

server.listen(PORT, '0.0.0.0', () => {
  console.log(`Server running at http://0.0.0.0:${PORT}`);
});
