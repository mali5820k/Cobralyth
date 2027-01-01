// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
const vscode = require('vscode');
const cp = require('child_process');
const path = require('path');

let proc;
let pending = new Map();
let nextID = 1;
let recv = Buffer.alloc(0);
const compilerDiagnostics = new WeakMap();
const diagnostics = vscode.languages.createDiagnosticCollection('clyth');

function toRange(r) {
  return new vscode.Range(r.start.line, r.start.character, r.end.line, r.end.character);
}
function toPos(p) { return { line: p.line, character: p.character }; }
function docID(doc) { return { uri: doc.uri.toString() }; }

function send(msg) {
  const body = Buffer.from(JSON.stringify(msg), 'utf8');
  proc.stdin.write(`Content-Length: ${body.length}\r\n\r\n`);
  proc.stdin.write(body);
}
function notify(method, params) { send({ jsonrpc: '2.0', method, params }); }
function request(method, params) {
  const id = nextID++;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    send({ jsonrpc: '2.0', id, method, params });
  });
}
function handle(msg) {
  if (Object.prototype.hasOwnProperty.call(msg, 'id')) {
    const p = pending.get(msg.id);
    if (p) {
      pending.delete(msg.id);
      if (msg.error) p.reject(new Error(msg.error.message || JSON.stringify(msg.error)));
      else p.resolve(msg.result);
    }
    return;
  }
  if (msg.method === 'textDocument/publishDiagnostics') {
    const uri = vscode.Uri.parse(msg.params.uri);
    const ds = (msg.params.diagnostics || []).map(d => {
      const x = new vscode.Diagnostic(toRange(d.range), d.message, Math.max(0, (d.severity || 1) - 1));
      x.source = d.source || 'clyth-lsp';
      x.code = d.code;
      x.relatedInformation = (d.relatedInformation || []).map(item =>
        new vscode.DiagnosticRelatedInformation(new vscode.Location(
          vscode.Uri.parse(item.location.uri), toRange(item.location.range)), item.message));
      if (d.data?.hints?.length) x.message += '\n' + d.data.hints.join('\n');
      compilerDiagnostics.set(x, d);
      return x;
    });
    const open = vscode.workspace.textDocuments.find(doc => doc.uri.toString() === uri.toString());
    if (!open || msg.params.version == null || open.version === msg.params.version) diagnostics.set(uri, ds);
  }
}
function consume(data) {
  recv = Buffer.concat([recv, data]);
  while (true) {
    const split = recv.indexOf('\r\n\r\n');
    if (split < 0) return;
    const header = recv.slice(0, split).toString('ascii');
    const m = /content-length:\s*(\d+)/i.exec(header);
    if (!m) { recv = Buffer.alloc(0); return; }
    const len = Number(m[1]);
    const start = split + 4;
    if (recv.length < start + len) return;
    const body = recv.slice(start, start + len).toString('utf8');
    recv = recv.slice(start + len);
    try { handle(JSON.parse(body)); } catch (e) { console.error('clyth-lsp message error', e); }
  }
}
function bundledServer(context) {
  const platform = process.platform;
  const arch = process.arch;
  const ext = platform === 'win32' ? '.exe' : '';
  return path.join(context.extensionPath, 'bin', `${platform}-${arch}`, `clyth-lsp${ext}`);
}
async function activate(context) {
  const configured = vscode.workspace.getConfiguration('clyth').get('lsp.path', '').trim();
  const command = configured || bundledServer(context);
  proc = cp.spawn(command, [], { stdio: ['pipe', 'pipe', 'pipe'] });
  proc.stdout.on('data', consume);
  proc.stderr.on('data', d => console.error(`[clyth-lsp] ${d.toString()}`));
  proc.on('error', e => vscode.window.showErrorMessage(`Unable to start clyth-lsp: ${e.message}`));
  proc.on('exit', code => { if (code && code !== 0) vscode.window.showErrorMessage(`clyth-lsp exited with code ${code}`); });

  const root = vscode.workspace.workspaceFolders?.[0]?.uri.toString() || null;
  const identifierSegmentation = () => {
    const cfg = vscode.workspace.getConfiguration('clyth');
    return {
      enabled: cfg.get('identifierSegmentation.enabled', true),
      separator: cfg.get('identifierSegmentation.separator', '-')
    };
  };
  await request('initialize', {
    processId: process.pid,
    rootUri: root,
    capabilities: { textDocument: { inlayHint: {} } },
    initializationOptions: { identifierSegmentation: identifierSegmentation(),
      compilerModules: vscode.workspace.getConfiguration('clyth').get('lsp.compilerModules', []) }
  });
  notify('initialized', {});

  const open = doc => {
    if (doc.languageId === 'clyth') notify('textDocument/didOpen', { textDocument: { uri: doc.uri.toString(), languageId: 'clyth', version: doc.version, text: doc.getText() } });
  };
  vscode.workspace.textDocuments.forEach(open);
  context.subscriptions.push(vscode.workspace.onDidOpenTextDocument(open));
  context.subscriptions.push(vscode.workspace.onDidChangeTextDocument(e => {
    if (e.document.languageId === 'clyth') notify('textDocument/didChange', { textDocument: { uri: e.document.uri.toString(), version: e.document.version }, contentChanges: [{ text: e.document.getText() }] });
  }));
  context.subscriptions.push(vscode.workspace.onDidCloseTextDocument(doc => {
    if (doc.languageId === 'clyth') { notify('textDocument/didClose', { textDocument: docID(doc) }); diagnostics.delete(doc.uri); }
  }));
  context.subscriptions.push(vscode.workspace.onDidChangeConfiguration(e => {
    if (e.affectsConfiguration('clyth.identifierSegmentation')) {
      notify('workspace/didChangeConfiguration', { settings: { identifierSegmentation: identifierSegmentation() } });
    }
  }));

  const sel = { language: 'clyth', scheme: 'file' };
  context.subscriptions.push(diagnostics);

  // Keep this legend in lock-step with clyth-lsp. Semantic tokens make callable
  // type declarations visually distinct from invocation expressions and distinguish
  // package imports from quoted source-file imports.
  const semanticLegend = new vscode.SemanticTokensLegend(
    ['namespace', 'type', 'typeParameter', 'function', 'variable', 'string'],
    ['declaration', 'readonly']
  );
  context.subscriptions.push(vscode.languages.registerDocumentSemanticTokensProvider(sel, {
    async provideDocumentSemanticTokens(doc) {
      const r = await request('textDocument/semanticTokens/full', { textDocument: docID(doc) });
      return new vscode.SemanticTokens(new Uint32Array(r?.data || []));
    }
  }, semanticLegend));
  context.subscriptions.push(vscode.languages.registerInlayHintsProvider(sel, {
    async provideInlayHints(doc, range) {
      const cfg = identifierSegmentation();
      if (!cfg.enabled) return [];
      const r = await request('textDocument/inlayHint', {
        textDocument: docID(doc),
        range: { start: toPos(range.start), end: toPos(range.end) }
      });
      return (r || []).map(h => {
        const hint = new vscode.InlayHint(new vscode.Position(h.position.line, h.position.character), h.label);
        if (h.tooltip) {
          const value = typeof h.tooltip === 'string' ? h.tooltip : (h.tooltip.value || '');
          hint.tooltip = new vscode.MarkdownString(value);
        }
        hint.paddingLeft = Boolean(h.paddingLeft);
        hint.paddingRight = Boolean(h.paddingRight);
        return hint;
      });
    }
  }));
  context.subscriptions.push(vscode.languages.registerCompletionItemProvider(sel, {
    async provideCompletionItems(doc, pos) {
      const r = await request('textDocument/completion', { textDocument: docID(doc), position: toPos(pos) });
      return (r?.items || []).map(i => { const x = new vscode.CompletionItem(i.label, Math.max(0, (i.kind || 1) - 1)); x.detail = i.detail;
        if (i.textEdit) {
          x.range = toRange(i.textEdit.range);
          x.insertText = i.textEdit.newText;
          x.filterText = i.textEdit.newText;
        }
        return x; });
    }
  }, '.', ':', '-'));
  context.subscriptions.push(vscode.languages.registerHoverProvider(sel, {
    async provideHover(doc, pos) {
      const r = await request('textDocument/hover', { textDocument: docID(doc), position: toPos(pos) });
      if (!r) return null;
      const value = typeof r.contents === 'string' ? r.contents : (r.contents?.value || '');
      return new vscode.Hover(new vscode.MarkdownString(value), r.range ? toRange(r.range) : undefined);
    }
  }));
  context.subscriptions.push(vscode.languages.registerDefinitionProvider(sel, {
    async provideDefinition(doc, pos) {
      const r = await request('textDocument/definition', { textDocument: docID(doc), position: toPos(pos) });
      return r ? new vscode.Location(vscode.Uri.parse(r.uri), toRange(r.range)) : null;
    }
  }));
  context.subscriptions.push(vscode.languages.registerReferenceProvider(sel, {
    async provideReferences(doc, pos) {
      const r = await request('textDocument/references', { textDocument: docID(doc), position: toPos(pos), context: { includeDeclaration: true } });
      return (r || []).map(x => new vscode.Location(vscode.Uri.parse(x.uri), toRange(x.range)));
    }
  }));
  context.subscriptions.push(vscode.languages.registerDocumentSymbolProvider(sel, {
    async provideDocumentSymbols(doc) {
      const r = await request('textDocument/documentSymbol', { textDocument: docID(doc) });
      return (r || []).map(x => new vscode.DocumentSymbol(x.name, x.detail || '', Math.max(0, (x.kind || 1) - 1), toRange(x.range), toRange(x.selectionRange)));
    }
  }));
  context.subscriptions.push(vscode.commands.registerCommand('clyth.applyCheckedEdit', async change => {
    const doc = vscode.workspace.textDocuments.find(d => d.uri.toString() === change.textDocument.uri);
    if (!doc || doc.version !== change.textDocument.version) {
      vscode.window.showInformationMessage('The document changed. Request the correction again.');
      return;
    }
    const edit = new vscode.WorkspaceEdit();
    for (const entry of change.edits) edit.replace(doc.uri, toRange(entry.range), entry.newText);
    await vscode.workspace.applyEdit(edit);
  }));
  context.subscriptions.push(vscode.languages.registerCodeActionsProvider(sel, {
    async provideCodeActions(doc, range, context) {
      const diagnostics = context.diagnostics.map(d => compilerDiagnostics.get(d)).filter(Boolean);
      if (!diagnostics.length) return [];
      const version = doc.version;
      const proposals = await request('textDocument/codeAction', { textDocument: docID(doc),
        range: { start: toPos(range.start), end: toPos(range.end) }, context: { diagnostics } });
      if (doc.version !== version) return [];
      const actions = [];
      for (const proposal of proposals || []) {
        const changes = proposal.edit?.documentChanges;
        if (changes?.length !== 1 || changes[0].textDocument?.uri !== doc.uri.toString() ||
            changes[0].textDocument.version !== version) continue;
        const action = new vscode.CodeAction(proposal.title, vscode.CodeActionKind.QuickFix);
        action.command = { title: proposal.title, command: 'clyth.applyCheckedEdit', arguments: changes };
        actions.push(action);
      }
      return actions;
    }
  }, { providedCodeActionKinds: [vscode.CodeActionKind.QuickFix] }));
  context.subscriptions.push(vscode.languages.registerRenameProvider(sel, {
    async provideRenameEdits(doc, pos, newName) {
      const r = await request('textDocument/rename', { textDocument: docID(doc), position: toPos(pos), newName });
      if (!r?.changes) return null;
      const edit = new vscode.WorkspaceEdit();
      for (const [uri, edits] of Object.entries(r.changes)) for (const e of edits) edit.replace(vscode.Uri.parse(uri), toRange(e.range), e.newText);
      return edit;
    }
  }));
}
async function deactivate() {
  if (!proc) return;
  try { await request('shutdown', null); notify('exit', null); } catch (_) {}
  proc.kill();
  proc = undefined;
}
module.exports = { activate, deactivate };
