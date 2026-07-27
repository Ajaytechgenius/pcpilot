import React, { useState, useEffect, useRef, useCallback } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { 
  Menu, X, Send, Mic, Paperclip, Settings, 
  Bot, Zap, Shield, FileText, Terminal, 
  Monitor, MousePointer, Key, Database,
  Bell, ChevronLeft, ChevronRight, MoreVertical,
  Search, Filter, Download, Upload, RefreshCw,
  AlertTriangle, CheckCircle, XCircle, Info,
  Copy, Edit, Trash2, Plus, Minus, Eye, EyeOff,
  Maximize, Minimize, RotateCcw, Sparkles,
  Brain, Globe, Server, HardDrive, Layers,
  Sidebar, LayoutDashboard, MessageSquare,
  Activity, Target, Command, KeyRound
} from 'lucide-react'
import { toast } from 'sonner'

// Types
interface Message {
  id: string
  role: 'user' | 'assistant' | 'system' | 'tool'
  content: string
  timestamp: Date
  metadata?: {
    model?: string
    provider?: string
    tokens?: number
    toolCalls?: ToolCall[]
    screenshots?: string[]
  }
}

interface ToolCall {
  id: string
  name: string
  arguments: Record<string, any>
  result?: any
}

interface Conversation {
  id: string
  title: string
  messages: Message[]
  createdAt: Date
  updatedAt: Date
  model?: string
  provider?: string
}

interface Provider {
  id: string
  name: string
  enabled: boolean
  models: Model[]
  status: 'connected' | 'disconnected' | 'error'
  defaultModel?: string
}

interface Model {
  id: string
  name: string
  provider: string
  capabilities: string[]
  contextWindow: number
}

interface Permission {
  capability: string
  policy: 'allow' | 'deny' | 'ask'
  apps: Record<string, 'allow' | 'deny' | 'ask'>
}

interface AuditEntry {
  id: string
  timestamp: Date
  eventType: string
  capability?: string
  appName?: string
  action: string
  result: 'success' | 'failure' | 'blocked' | 'pending'
  details: string
}

interface Skill {
  id: string
  name: string
  description: string
  enabled: boolean
  capabilities: string[]
  version: string
}

interface AutopilotStatus {
  running: boolean
  currentStep: number
  totalSteps: number
  currentAction?: string
  paused: boolean
  captchaDetected: boolean
}

interface AppSettings {
  theme: 'light' | 'dark' | 'system'
  language: string
  sidebarWidth: number
  enableAnimations: boolean
  showTrayIcon: boolean
  startMinimized: boolean
}

// Mock data generators
const generateMockProviders = (): Provider[] => [
  {
    id: 'openrouter',
    name: 'OpenRouter',
    enabled: true,
    status: 'connected',
    defaultModel: 'anthropic/claude-3.5-sonnet',
    models: [
      { id: 'anthropic/claude-3.5-sonnet', name: 'Claude 3.5 Sonnet', provider: 'openrouter', capabilities: ['chat', 'vision', 'tools'], contextWindow: 200000 },
      { id: 'anthropic/claude-3-opus', name: 'Claude 3 Opus', provider: 'openrouter', capabilities: ['chat', 'vision', 'tools'], contextWindow: 200000 },
      { id: 'google/gemini-pro-1.5', name: 'Gemini Pro 1.5', provider: 'openrouter', capabilities: ['chat', 'vision', 'tools'], contextWindow: 1000000 },
      { id: 'meta-llama/llama-3.1-405b-instruct', name: 'Llama 3.1 405B', provider: 'openrouter', capabilities: ['chat', 'tools'], contextWindow: 128000 },
    ]
  },
  {
    id: 'openai',
    name: 'OpenAI',
    enabled: true,
    status: 'connected',
    defaultModel: 'gpt-4o',
    models: [
      { id: 'gpt-4o', name: 'GPT-4o', provider: 'openai', capabilities: ['chat', 'vision', 'tools'], contextWindow: 128000 },
      { id: 'gpt-4o-mini', name: 'GPT-4o Mini', provider: 'openai', capabilities: ['chat', 'vision', 'tools'], contextWindow: 128000 },
      { id: 'o1-preview', name: 'o1 Preview', provider: 'openai', capabilities: ['chat', 'reasoning'], contextWindow: 128000 },
    ]
  },
  {
    id: 'nvidia',
    name: 'NVIDIA NIM',
    enabled: true,
    status: 'connected',
    defaultModel: 'nvidia/nemotron-3-ultra',
    models: [
      { id: 'nvidia/nemotron-3-ultra', name: 'Nemotron 3 Ultra', provider: 'nvidia', capabilities: ['chat', 'reasoning'], contextWindow: 16384 },
      { id: 'nvidia/llama-3.1-nemotron-70b-instruct', name: 'Llama 3.1 Nemotron 70B', provider: 'nvidia', capabilities: ['chat'], contextWindow: 128000 },
    ]
  },
  {
    id: 'ollama',
    name: 'Ollama (Local)',
    enabled: true,
    status: 'connected',
    defaultModel: 'llama3.1:8b',
    models: [
      { id: 'llama3.1:8b', name: 'Llama 3.1 8B', provider: 'ollama', capabilities: ['chat', 'local'], contextWindow: 8192 },
      { id: 'llama3.1:70b', name: 'Llama 3.1 70B', provider: 'ollama', capabilities: ['chat', 'local'], contextWindow: 8192 },
      { id: 'codellama:34b', name: 'CodeLlama 34B', provider: 'ollama', capabilities: ['chat', 'code', 'local'], contextWindow: 16384 },
      { id: 'qwen2.5:32b', name: 'Qwen 2.5 32B', provider: 'ollama', capabilities: ['chat', 'local'], contextWindow: 32768 },
    ]
  },
  {
    id: 'groq',
    name: 'Groq',
    enabled: true,
    status: 'connected',
    defaultModel: 'llama-3.1-70b-versatile',
    models: [
      { id: 'llama-3.1-70b-versatile', name: 'Llama 3.1 70B', provider: 'groq', capabilities: ['chat', 'fast'], contextWindow: 32768 },
      { id: 'llama-3.1-8b-instant', name: 'Llama 3.1 8B Instant', provider: 'groq', capabilities: ['chat', 'fast'], contextWindow: 32768 },
      { id: 'mixtral-8x7b-32768', name: 'Mixtral 8x7B', provider: 'groq', capabilities: ['chat', 'fast'], contextWindow: 32768 },
    ]
  },
  {
    id: 'together',
    name: 'Together AI',
    enabled: false,
    status: 'disconnected',
    defaultModel: 'meta-llama/Meta-Llama-3.1-405B-Instruct-Turbo',
    models: [
      { id: 'meta-llama/Meta-Llama-3.1-405B-Instruct-Turbo', name: 'Llama 3.1 405B Turbo', provider: 'together', capabilities: ['chat'], contextWindow: 128000 },
    ]
  },
  {
    id: 'llamacpp',
    name: 'llama.cpp (Local)',
    enabled: true,
    status: 'connected',
    defaultModel: 'llama-3.1-8b-instruct-q4_k_m.gguf',
    models: [
      { id: 'llama-3.1-8b-instruct-q4_k_m.gguf', name: 'Llama 3.1 8B Q4_K_M', provider: 'llamacpp', capabilities: ['chat', 'local', 'gguf'], contextWindow: 8192 },
    ]
  },
]

const generateMockSkills = (): Skill[] => [
  { id: 'browser', name: 'Browser Automation', description: 'Navigate, click, type, extract data from web pages', enabled: true, capabilities: ['browser.navigate', 'browser.click', 'browser.type', 'browser.extract', 'browser.screenshot'], version: '1.0.0' },
  { id: 'file_ops', name: 'File Operations', description: 'Read, write, list, search files and directories', enabled: true, capabilities: ['fs.read', 'fs.write', 'fs.list', 'fs.delete'], version: '1.0.0' },
  { id: 'terminal', name: 'Terminal/Shell', description: 'Execute commands, run scripts, manage processes', enabled: true, capabilities: ['shell.exec', 'process.spawn', 'process.list'], version: '1.0.0' },
  { id: 'window_mgmt', name: 'Window Management', description: 'List, focus, move, resize, minimize windows', enabled: true, capabilities: ['window.list', 'window.focus', 'window.move', 'window.resize'], version: '1.0.0' },
  { id: 'text_input', name: 'Text Input', description: 'Type text, press keys, send hotkeys', enabled: true, capabilities: ['input.keyboard', 'input.hotkey'], version: '1.0.0' },
  { id: 'ocr', name: 'OCR & Text Extraction', description: 'Extract text from screen regions using Tesseract/EasyOCR', enabled: true, capabilities: ['screen.capture', 'ocr.extract'], version: '1.0.0' },
  { id: 'clipboard', name: 'Clipboard', description: 'Read and write clipboard contents', enabled: true, capabilities: ['clipboard.read', 'clipboard.write'], version: '1.0.0' },
  { id: 'code', name: 'Code Editing', description: 'Edit files with LSP support, format, refactor', enabled: true, capabilities: ['fs.read', 'fs.write', 'code.lsp', 'code.format'], version: '1.0.0' },
  { id: 'vision', name: 'Computer Vision', description: 'Template matching, UI element detection, CAPTCHA detection', enabled: true, capabilities: ['vision.template_match', 'vision.ui_detect', 'vision.captcha_detect'], version: '1.0.0' },
]

const generateMockConversations = (): Conversation[] => [
  {
    id: 'conv-1',
    title: 'Automate daily backup script',
    messages: [
      { id: 'msg-1', role: 'user', content: 'Can you create a PowerShell script that backs up my Documents folder to an external drive every day at 2 AM?', timestamp: new Date(Date.now() - 3600000) },
      { id: 'msg-2', role: 'assistant', content: 'I\'ll help you create a daily backup script. Let me first check your system and then create the script.', timestamp: new Date(Date.now() - 3590000), metadata: { model: 'claude-3.5-sonnet', provider: 'openrouter', tokens: 156 } },
      { id: 'msg-3', role: 'assistant', content: 'Here\'s a PowerShell script that will backup your Documents folder:\n\n```powershell\n$source = \"$env:USERPROFILE\\Documents\"\n$dest = \"E:\\Backups\\Documents_$(Get-Date -Format \"yyyy-MM-dd\")\"\n\nif (Test-Path $source) {\n    Copy-Item -Path $source -Destination $dest -Recurse -Force\n    Write-Host \"Backup completed to $dest\"\n} else {\n    Write-Error \"Source folder not found: $source\"\n}\n```\n\nWould you like me to save this as a scheduled task?', timestamp: new Date(Date.now() - 3580000), metadata: { model: 'claude-3.5-sonnet', provider: 'openrouter', tokens: 289 } },
    ],
    createdAt: new Date(Date.now() - 3600000),
    updatedAt: new Date(Date.now() - 3580000),
    model: 'claude-3.5-sonnet',
    provider: 'openrouter',
  },
  {
    id: 'conv-2',
    title: 'Fix Git merge conflict',
    messages: [
      { id: 'msg-4', role: 'user', content: 'I have a merge conflict in package.json. Can you help me resolve it?', timestamp: new Date(Date.now() - 7200000) },
      { id: 'msg-5', role: 'assistant', content: 'Sure! Please share the conflicted file content and I\'ll help you resolve it.', timestamp: new Date(Date.now() - 7190000), metadata: { model: 'gpt-4o', provider: 'openai', tokens: 45 } },
    ],
    createdAt: new Date(Date.now() - 7200000),
    updatedAt: new Date(Date.now() - 7190000),
    model: 'gpt-4o',
    provider: 'openai',
  },
]

// API functions (replace with real Tauri commands)
const api = {
  getConversations: async (): Promise<Conversation[]> => {
    await new Promise(r => setTimeout(r, 100))
    return generateMockConversations()
  },
  createConversation: async (title?: string): Promise<Conversation> => {
    await new Promise(r => setTimeout(r, 100))
    return {
      id: `conv-${Date.now()}`,
      title: title || 'New Conversation',
      messages: [],
      createdAt: new Date(),
      updatedAt: new Date(),
    }
  },
  deleteConversation: async (id: string): Promise<void> => {
    await new Promise(r => setTimeout(r, 100))
  },
  sendMessage: async (conversationId: string, content: string, model?: string): Promise<Message> => {
    await new Promise(r => setTimeout(r, 500))
    return {
      id: `msg-${Date.now()}`,
      role: 'assistant',
      content: `This is a mock response to: "${content}". In the real app, this would come from the AI provider.`,
      timestamp: new Date(),
      metadata: { model: model || 'claude-3.5-sonnet', provider: 'openrouter', tokens: Math.floor(Math.random() * 500) + 100 },
    }
  },
  getProviders: async (): Promise<Provider[]> => {
    await new Promise(r => setTimeout(r, 100))
    return generateMockProviders()
  },
  getSkills: async (): Promise<Skill[]> => {
    await new Promise(r => setTimeout(r, 100))
    return generateMockSkills()
  },
  toggleSkill: async (id: string, enabled: boolean): Promise<void> => {
    await new Promise(r => setTimeout(r, 100))
  },
  getAutopilotStatus: async (): Promise<AutopilotStatus> => {
    await new Promise(r => setTimeout(r, 100))
    return { running: false, currentStep: 0, totalSteps: 0, paused: false, captchaDetected: false }
  },
  startAutopilot: async (task: string): Promise<void> => {
    await new Promise(r => setTimeout(r, 100))
    toast.success('Autopilot started', { description: `Task: ${task}` })
  },
  stopAutopilot: async (): Promise<void> => {
    await new Promise(r => setTimeout(r, 100))
    toast.info('Autopilot stopped')
  },
  getPermissions: async (): Promise<Permission[]> => {
    await new Promise(r => setTimeout(r, 100))
    return [
      { capability: 'screen.capture', policy: 'allow', apps: {} },
      { capability: 'input.keyboard', policy: 'ask', apps: { 'chrome.exe': 'allow', 'code.exe': 'allow' } },
      { capability: 'input.mouse', policy: 'ask', apps: { 'chrome.exe': 'allow', 'code.exe': 'allow' } },
      { capability: 'fs.read', policy: 'allow', apps: {} },
      { capability: 'fs.write', policy: 'ask', apps: {} },
      { capability: 'fs.delete', policy: 'deny', apps: {} },
      { capability: 'shell.exec', policy: 'deny', apps: { 'powershell.exe': 'ask', 'cmd.exe': 'ask', 'wt.exe': 'ask' } },
      { capability: 'net.http', policy: 'ask', apps: {} },
      { capability: 'window.list', policy: 'allow', apps: {} },
      { capability: 'window.control', policy: 'ask', apps: {} },
    ]
  },
  updatePermission: async (capability: string, policy: 'allow' | 'deny' | 'ask'): Promise<void> => {
    await new Promise(r => setTimeout(r, 100))
  },
  getAuditLog: async (limit = 100): Promise<AuditEntry[]> => {
    await new Promise(r => setTimeout(r, 100))
    const events = [
      { eventType: 'PermissionCheck', action: 'Checked screen.capture for chrome.exe', result: 'success' as const },
      { eventType: 'PermissionCheck', action: 'Checked input.mouse for code.exe', result: 'success' as const },
      { eventType: 'ToolCall', action: 'Executed browser.navigate to github.com', result: 'success' as const },
      { eventType: 'ToolCall', action: 'Executed fs.write to C:\\Users\\test.txt', result: 'success' as const },
      { eventType: 'AutopilotStep', action: 'Autopilot step 3: Clicked submit button', result: 'success' as const },
      { eventType: 'CaptchaDetected', action: 'CAPTCHA detected on login page', result: 'blocked' as const },
      { eventType: 'ConfigChange', action: 'Updated ai.default_provider to openrouter', result: 'success' as const },
    ]
    return events.map((e, i) => ({
      id: `audit-${i}`,
      timestamp: new Date(Date.now() - i * 300000),
      capability: undefined,
      appName: undefined,
      ...e,
      details: e.action,
    }))
  },
  getSettings: async (): Promise<AppSettings> => {
    await new Promise(r => setTimeout(r, 50))
    return {
      theme: 'system',
      language: 'en',
      sidebarWidth: 280,
      enableAnimations: true,
      showTrayIcon: true,
      startMinimized: false,
    }
  },
  updateSettings: async (settings: Partial<AppSettings>): Promise<void> => {
    await new Promise(r => setTimeout(r, 100))
  },
}

// Components
const Sidebar = ({ 
  activeTab, 
  onTabChange, 
  conversations, 
  onNewChat,
  onDeleteConversation,
  sidebarWidth,
  onSidebarResize 
}: {
  activeTab: string
  onTabChange: (tab: string) => void
  conversations: Conversation[]
  onNewChat: () => void
  onDeleteConversation: (id: string) => void
  sidebarWidth: number
  onSidebarResize: (width: number) => void
}) => {
  const tabs = [
    { id: 'chats', label: 'Chats', icon: MessageSquare },
    { id: 'autopilot', label: 'Autopilot', icon: Zap },
    { id: 'skills', label: 'Skills', icon: Bot },
    { id: 'permissions', label: 'Permissions', icon: Shield },
    { id: 'audit', label: 'Audit Log', icon: Database },
    { id: 'settings', label: 'Settings', icon: Settings },
  ]

  const resizingRef = useRef(false)
  const startXRef = useRef(0)
  const startWidthRef = useRef(0)

  const handleMouseDown = (e: React.MouseEvent) => {
    resizingRef.current = true
    startXRef.current = e.clientX
    startWidthRef.current = sidebarWidth
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
  }

  useEffect(() => {
    const handleMouseMove = (e: MouseEvent) => {
      if (!resizingRef.current) return
      const newWidth = Math.max(200, Math.min(600, startWidthRef.current + (e.clientX - startXRef.current)))
      onSidebarResize(newWidth)
    }

    const handleMouseUp = () => {
      resizingRef.current = false
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
    }

    if (resizingRef.current) {
      document.addEventListener('mousemove', handleMouseMove)
      document.addEventListener('mouseup', handleMouseUp)
    }

    return () => {
      document.removeEventListener('mousemove', handleMouseMove)
      document.removeEventListener('mouseup', handleMouseUp)
    }
  }, [onSidebarResize])

  return (
    <div className="flex flex-col h-full bg-surface border-r border-border" style={{ width: sidebarWidth, minWidth: 200, maxWidth: 600 }}>
      {/* Header */}
      <div className="flex items-center justify-between p-4 border-b border-border">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-accent flex items-center justify-center">
            <Bot className="w-5 h-5 text-white" />
          </div>
          <span className="font-semibold text-lg text-text-primary">PC Pilot</span>
        </div>
        <button 
          className="btn-ghost btn-sm p-2"
          onClick={onNewChat}
          title="New Chat"
        >
          <Plus className="w-4 h-4" />
        </button>
      </div>

      {/* Tab Navigation */}
      <div className="flex flex-wrap gap-1 px-3 py-2 border-b border-border">
        {tabs.map(tab => {
          const Icon = tab.icon
          const isActive = activeTab === tab.id
          return (
            <button
              key={tab.id}
              onClick={() => onTabChange(tab.id)}
              className={`flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-all ${
                isActive 
                  ? 'bg-accent-light text-accent-text' 
                  : 'text-text-tertiary hover:bg-surface-hover hover:text-text-primary'
              }`}
              title={tab.label}
            >
              <Icon className="w-4 h-4" />
              <span className="hidden sm:inline">{tab.label}</span>
            </button>
          )
        })}
      </div>

      {/* Tab Content */}
      <div className="flex-1 overflow-auto p-3">
        {activeTab === 'chats' && (
          <ChatList 
            conversations={conversations} 
            onDelete={onDeleteConversation}
          />
        )}
        {activeTab === 'autopilot' && <AutopilotPanel />}
        {activeTab === 'skills' && <SkillsPanel />}
        {activeTab === 'permissions' && <PermissionsPanel />}
        {activeTab === 'audit' && <AuditPanel />}
        {activeTab === 'settings' && <SettingsPanel />}
      </div>

      {/* Resize Handle */}
      <div 
        className="w-full h-1 cursor-col-resize hover:bg-border-strong transition-colors"
        onMouseDown={handleMouseDown}
        style={{ position: 'absolute', right: -1, bottom: 0, top: 0, zIndex: 10 }}
        aria-label="Resize sidebar"
      />
    </div>
  )
}

const ChatList = ({ conversations, onDelete }: { conversations: Conversation[]; onDelete: (id: string) => void }) => {
  if (conversations.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-full text-text-muted p-8">
        <MessageSquare className="w-12 h-12 mb-4 opacity-50" />
        <p className="text-center">No conversations yet</p>
        <p className="text-sm mt-1">Click "New Chat" to start</p>
      </div>
    )
  }

  return (
    <div className="space-y-1">
      {conversations.map(conv => (
        <div 
          key={conv.id} 
          className="group relative p-3 rounded-lg hover:bg-surface-hover cursor-pointer transition-colors"
        >
          <div className="flex items-start justify-between gap-2">
            <div className="flex-1 min-w-0">
              <p className="font-medium text-text-primary truncate">{conv.title}</p>
              <p className="text-xs text-text-muted truncate mt-1">
                {conv.messages[conv.messages.length - 1]?.content.slice(0, 50)}...
              </p>
              <p className="text-xs text-text-muted mt-1">
                {formatRelativeTime(conv.updatedAt)}
              </p>
            </div>
            <button
              onClick={(e) => { e.stopPropagation(); onDelete(conv.id) }}
              className="btn-ghost btn-sm p-1.5 opacity-0 group-hover:opacity-100 transition-opacity text-text-muted hover:text-error"
              title="Delete conversation"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>
        </div>
      ))}
    </div>
  )
}

const AutopilotPanel = () => {
  const [status, setStatus] = useState<AutopilotStatus>({ running: false, currentStep: 0, totalSteps: 0, paused: false, captchaDetected: false })
  const [task, setTask] = useState('')
  const [history, setHistory] = useState<string[]>([])
  const queryClient = useQueryClient()

  const { mutate: startAuto } = useMutation({ 
    mutationFn: api.startAutopilot,
    onSuccess: () => {
      setStatus(s => ({ ...s, running: true, paused: false }))
      queryClient.invalidateQueries({ queryKey: ['autopilot'] })
    }
  })
  
  const { mutate: stopAuto } = useMutation({ 
    mutationFn: api.stopAutopilot,
    onSuccess: () => setStatus(s => ({ ...s, running: false, paused: false }))
  })

  const handleStart = () => {
    if (task.trim()) {
      startAuto(task)
      setHistory(h => [task, ...h.slice(0, 9)])
      setTask('')
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="font-semibold text-text-primary">Autopilot</h3>
        <span className={`badge ${status.running ? (status.paused ? 'badge-warning' : 'badge-success') : 'badge'}`}>
          {status.running ? (status.paused ? 'Paused' : 'Running') : 'Stopped'}
        </span>
      </div>

      {status.captchaDetected && (
        <div className="p-3 rounded-lg bg-warning-light border border-warning text-warning-text flex items-center gap-2 animate-pulse">
          <AlertTriangle className="w-5 h-5 flex-shrink-0" />
          <span className="text-sm font-medium">CAPTCHA Detected - Autopilot Paused</span>
        </div>
      )}

      <div className="space-y-2">
        <textarea
          value={task}
          onChange={e => setTask(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleStart() }}}
          placeholder="Describe the task for autopilot..."
          className="input min-h-[80px] resize-none"
          rows={3}
        />
        <div className="flex gap-2">
          <button 
            onClick={handleStart}
            disabled={!task.trim() || status.running}
            className="btn-primary flex-1"
          >
            <Zap className="w-4 h-4 mr-2" />
            {status.running ? 'Running...' : 'Start Autopilot'}
          </button>
          <button 
            onClick={() => stopAuto()}
            disabled={!status.running}
            className="btn-danger"
          >
            <X className="w-4 h-4 mr-2" />
            Stop
          </button>
        </div>
      </div>

      {status.running && (
        <div className="space-y-2 p-3 bg-surface-elevated rounded-lg border border-border">
          <div className="flex items-center justify-between text-sm">
            <span className="text-text-secondary">Progress</span>
            <span className="font-medium">{status.currentStep} / {status.totalSteps}</span>
          </div>
          <div className="h-2 bg-bg-tertiary rounded-full overflow-hidden">
            <div 
              className="h-full bg-accent transition-all duration-300"
              style={{ width: `${status.totalSteps > 0 ? (status.currentStep / status.totalSteps) * 100 : 0}%` }}
            />
          </div>
          {status.currentAction && (
            <p className="text-xs text-text-muted font-mono truncate">{status.currentAction}</p>
          )}
        </div>
      )}

      {history.length > 0 && (
        <div className="space-y-2">
          <h4 className="font-medium text-text-secondary">Recent Tasks</h4>
          {history.map((h, i) => (
            <div key={i} className="p-2 bg-surface-elevated rounded border border-border text-sm text-text-secondary">
              {h}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

const SkillsPanel = () => {
  const { data: skills = [], isLoading } = useQuery({ queryKey: ['skills'], queryFn: api.getSkills })
  const queryClient = useQueryClient()
  const { mutate: toggleSkill } = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) => api.toggleSkill(id, enabled),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['skills'] }),
  })

  if (isLoading) return <div className="flex items-center justify-center h-full"><div className="animate-spin w-6 h-6 border-2 border-accent border-t-transparent rounded-full" /></div>

  return (
    <div className="space-y-3">
      <h3 className="font-semibold text-text-primary">Skills</h3>
      <div className="space-y-2 max-h-[400px] overflow-auto">
        {skills.map(skill => (
          <div key={skill.id} className="card p-3 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className={`w-10 h-10 rounded-lg flex items-center justify-center ${skill.enabled ? 'bg-success-light' : 'bg-surface-hover'}`}>
                <Layers className={`w-5 h-5 ${skill.enabled ? 'text-success' : 'text-text-muted'}`} />
              </div>
              <div>
                <p className="font-medium text-text-primary">{skill.name}</p>
                <p className="text-xs text-text-muted">{skill.description}</p>
                <div className="flex flex-wrap gap-1 mt-1">
                  {skill.capabilities.slice(0, 3).map(cap => (
                    <span key={cap} className="badge badge-primary text-xs">{cap}</span>
                  ))}
                  {skill.capabilities.length > 3 && (
                    <span className="badge text-xs">+{skill.capabilities.length - 3} more</span>
                  )}
                </div>
              </div>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input
                type="checkbox"
                checked={skill.enabled}
                onChange={e => toggleSkill({ id: skill.id, enabled: e.target.checked })}
                className="sr-only peer"
              />
              <div className="w-11 h-6 bg-border peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-accent rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-accent"></div>
            </label>
          </div>
        ))}
      </div>
    </div>
  )
}

const PermissionsPanel = () => {
  const { data: permissions = [], isLoading } = useQuery({ queryKey: ['permissions'], queryFn: api.getPermissions })
  const queryClient = useQueryClient()
  const { mutate: updatePerm } = useMutation({
    mutationFn: ({ capability, policy }: { capability: string; policy: 'allow' | 'deny' | 'ask' }) => api.updatePermission(capability, policy),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['permissions'] }),
  })

  if (isLoading) return <div className="flex items-center justify-center h-full"><div className="animate-spin w-6 h-6 border-2 border-accent border-t-transparent rounded-full" /></div>

  const grouped = permissions.reduce((acc, p) => {
    const cat = p.capability.split('.')[0]
    if (!acc[cat]) acc[cat] = []
    acc[cat].push(p)
    return acc
  }, {} as Record<string, Permission[]>)

  return (
    <div className="space-y-4">
      <h3 className="font-semibold text-text-primary">Permissions</h3>
      <p className="text-sm text-text-muted">Manage what the AI can do on your system</p>
      
      <div className="space-y-4 max-h-[500px] overflow-auto">
        {Object.entries(grouped).map(([category, perms]) => (
          <div key={category} className="space-y-2">
            <h4 className="text-xs font-semibold text-text-muted uppercase tracking-wider">{category}</h4>
            {perms.map(perm => (
              <div key={perm.capability} className="flex items-center justify-between p-3 bg-surface-elevated rounded-lg border border-border">
                <div className="flex items-center gap-3">
                  <span className="font-mono text-sm text-text-primary">{perm.capability}</span>
                  <span className={`badge ${perm.policy === 'allow' ? 'badge-success' : perm.policy === 'deny' ? 'badge-error' : 'badge-warning'}`}>
                    {perm.policy}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  {['allow', 'deny', 'ask'].map(p => (
                    <button
                      key={p}
                      onClick={() => updatePerm({ capability: perm.capability, policy: p as any })}
                      className={`px-3 py-1.5 text-xs rounded font-medium transition-colors ${
                        perm.policy === p 
                          ? (p === 'allow' ? 'bg-success-light text-success-text' : p === 'deny' ? 'bg-error-light text-error-text' : 'bg-warning-light text-warning-text')
                          : 'bg-surface-hover text-text-secondary hover:bg-surface-active'
                      }`}
                    >
                      {p.charAt(0).toUpperCase() + p.slice(1)}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  )
}

const AuditPanel = () => {
  const { data: logs = [], isLoading } = useQuery({ queryKey: ['audit'], queryFn: () => api.getAuditLog(200) })
  const [filter, setFilter] = useState('all')

  if (isLoading) return <div className="flex items-center justify-center h-full"><div className="animate-spin w-6 h-6 border-2 border-accent border-t-transparent rounded-full" /></div>

  const filtered = filter === 'all' ? logs : logs.filter(l => l.result === filter)

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="font-semibold text-text-primary">Audit Log</h3>
        <select
          value={filter}
          onChange={e => setFilter(e.target.value)}
          className="input w-auto px-3 py-1 text-sm"
        >
          <option value="all">All Events</option>
          <option value="success">Success</option>
          <option value="failure">Failed</option>
          <option value="blocked">Blocked</option>
        </select>
      </div>

      <div className="max-h-[500px] overflow-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-text-muted border-b border-border">
              <th className="pb-2 font-medium">Time</th>
              <th className="pb-2 font-medium">Event</th>
              <th className="pb-2 font-medium">Action</th>
              <th className="pb-2 font-medium">Result</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map(log => (
              <tr key={log.id} className="border-b border-border/50 hover:bg-surface-hover">
                <td className="py-2 text-text-muted font-mono">{formatTime(log.timestamp)}</td>
                <td className="py-2 text-text-secondary">{log.eventType}</td>
                <td className="py-2 text-text-primary truncate max-w-[300px]">{log.action}</td>
                <td className="py-2">
                  <span className={`badge ${log.result === 'success' ? 'badge-success' : log.result === 'failure' ? 'badge-error' : log.result === 'blocked' ? 'badge-error' : 'badge-warning'}`}>
                    {log.result}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {filtered.length === 0 && (
          <div className="text-center py-8 text-text-muted">No audit entries found</div>
        )}
      </div>
    </div>
  )
}

const SettingsPanel = () => {
  const { data: settings, isLoading } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings })
  const queryClient = useQueryClient()
  const { mutate: updateSettings } = useMutation({
    mutationFn: api.updateSettings,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['settings'] }),
  })

  if (isLoading) return <div className="flex items-center justify-center h-full"><div className="animate-spin w-6 h-6 border-2 border-accent border-t-transparent rounded-full" /></div>

  return (
    <div className="space-y-6 max-w-md">
      <h3 className="font-semibold text-text-primary">Settings</h3>

      <div className="space-y-4">
        <h4 className="font-medium text-text-secondary">Appearance</h4>
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <p className="font-medium text-text-primary">Theme</p>
              <p className="text-sm text-text-muted">Choose color scheme</p>
            </div>
            <select
              value={settings?.theme}
              onChange={e => updateSettings({ theme: e.target.value as any })}
              className="input w-auto"
            >
              <option value="system">System</option>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </div>
          <div className="flex items-center justify-between">
            <div>
              <p className="font-medium text-text-primary">Animations</p>
              <p className="text-sm text-text-muted">Enable UI animations</p>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input
                type="checkbox"
                checked={settings?.enableAnimations}
                onChange={e => updateSettings({ enableAnimations: e.target.checked })}
                className="sr-only peer"
              />
              <div className="w-11 h-6 bg-border peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-accent rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-accent"></div>
            </label>
          </div>
        </div>

        <div className="pt-4 border-t border-border space-y-3">
          <h4 className="font-medium text-text-secondary">Application</h4>
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <p className="font-medium text-text-primary">Show tray icon</p>
                <p className="text-sm text-text-muted">Keep app running in system tray</p>
              </div>
              <label className="relative inline-flex items-center cursor-pointer">
                <input
                  type="checkbox"
                  checked={settings?.showTrayIcon}
                  onChange={e => updateSettings({ showTrayIcon: e.target.checked })}
                  className="sr-only peer"
                />
                <div className="w-11 h-6 bg-border peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-accent rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-accent"></div>
              </label>
            </div>
            <div className="flex items-center justify-between">
              <div>
                <p className="font-medium text-text-primary">Start minimized</p>
                <p className="text-sm text-text-muted">Start app minimized to tray</p>
              </div>
              <label className="relative inline-flex items-center cursor-pointer">
                <input
                  type="checkbox"
                  checked={settings?.startMinimized}
                  onChange={e => updateSettings({ startMinimized: e.target.checked })}
                  className="sr-only peer"
                />
                <div className="w-11 h-6 bg-border peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-accent rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-accent"></div>
              </label>
            </div>
          </div>
        </div>

        <div className="pt-4 border-t border-border space-y-3">
          <h4 className="font-medium text-text-secondary">Advanced</h4>
          <div className="space-y-3">
            <button className="btn-secondary w-full justify-start" onClick={() => toast.info('Config export not implemented yet')}>
              <Download className="w-4 h-4 mr-2" />
              Export Configuration
            </button>
            <button className="btn-secondary w-full justify-start" onClick={() => toast.info('Config import not implemented yet')}>
              <Upload className="w-4 h-4 mr-2" />
              Import Configuration
            </button>
            <button className="btn-ghost w-full justify-start text-error" onClick={() => toast.info('Reset not implemented yet')}>
              <RotateCcw className="w-4 h-4 mr-2" />
              Reset to Defaults
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

// Main Chat Area
const ChatArea = ({ 
  conversation, 
  onSendMessage, 
  isLoading,
  providers,
  selectedProvider,
  selectedModel,
  onProviderChange,
  onModelChange,
} : {
  conversation: Conversation | null
  onSendMessage: (content: string) => void
  isLoading: boolean
  providers: Provider[]
  selectedProvider: string
  selectedModel: string
  onProviderChange: (provider: string) => void
  onModelChange: (model: string) => void
}) => {
  const [input, setInput] = useState('')
  const [showAttachments, setShowAttachments] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [])

  useEffect(() => {
    scrollToBottom()
  }, [conversation, scrollToBottom])

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (input.trim() && !isLoading) {
      onSendMessage(input)
      setInput('')
      textareaRef.current?.style.setProperty('height', 'auto')
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit(e)
    }
  }

  const autoResize = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    const textarea = e.target
    textarea.style.height = 'auto'
    textarea.style.height = `${Math.min(textarea.scrollHeight, 200)}px`
  }

  if (!conversation) {
    return (
      <div className="flex flex-col h-full items-center justify-center bg-bg-secondary">
        <div className="text-center p-8">
          <Bot className="w-16 h-16 text-text-muted mx-auto mb-4" />
          <h2 className="text-2xl font-semibold text-text-primary mb-2">Welcome to PC Pilot</h2>
          <p className="text-text-secondary mb-6 max-w-md">
            Start a new conversation or select one from the sidebar to begin. 
            PC Pilot can help you automate tasks, write code, analyze screens, and control your PC.
          </p>
          <div className="flex flex-wrap gap-3 justify-center">
            {[
              'Create a backup script',
              'Analyze screen for CAPTCHA',
              'Automate browser task',
              'Fix Git merge conflict',
              'Write PowerShell command',
              'Extract text from image',
            ].map(suggestion => (
              <button
                key={suggestion}
                onClick={() => onSendMessage(suggestion)}
                className="btn-secondary text-sm"
              >
                {suggestion}
              </button>
            ))}
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col h-full bg-bg-primary">
      {/* Model Selector */}
      <div className="flex items-center justify-between p-4 border-b border-border bg-surface">
        <div className="flex items-center gap-3">
          <select
            value={selectedProvider}
            onChange={e => onProviderChange(e.target.value)}
            className="input w-auto px-3 py-1.5 text-sm bg-transparent border-border"
          >
            {providers.filter(p => p.enabled).map(p => (
              <option key={p.id} value={p.id}>
                {p.name} {p.status === 'connected' ? '●' : '○'}
              </option>
            ))}
          </select>
          <select
            value={selectedModel}
            onChange={e => onModelChange(e.target.value)}
            className="input w-auto px-3 py-1.5 text-sm bg-transparent border-border max-w-[200px]"
          >
            {providers.find(p => p.id === selectedProvider)?.models.map(m => (
              <option key={m.id} value={m.id}>{m.name}</option>
            ))}
          </select>
        </div>
        <div className="flex items-center gap-2">
          <span className="badge badge-primary text-xs">v0.1.0</span>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-6">
        {conversation.messages.map((msg, idx) => (
          <MessageBubble 
            key={msg.id} 
            message={msg} 
            isLast={idx === conversation.messages.length - 1}
          />
        ))}
        <div ref={messagesEndRef} />
      </div>

      {/* Input Area */}
      <div className="border-t border-border bg-surface p-4">
        <form onSubmit={handleSubmit} className="flex flex-col gap-2">
          <div className="flex items-end gap-2">
            <button
              type="button"
              onClick={() => setShowAttachments(!showAttachments)}
              className="btn-ghost p-2 text-text-tertiary hover:text-text-primary"
              title="Attach files"
            >
              <Paperclip className="w-5 h-5" />
            </button>
            
            <textarea
              ref={textareaRef}
              value={input}
              onChange={autoResize}
              onKeyDown={handleKeyDown}
              placeholder="Message PC Pilot... (Shift+Enter for new line)"
              className="flex-1 min-h-[44px] max-h-[200px] px-4 py-3 pr-12 resize-none"
              disabled={isLoading}
              rows={1}
            />
            
            <div className="flex items-center gap-1">
              <button
                type="button"
                className="btn-ghost p-2 text-text-tertiary hover:text-text-primary"
                title="Voice input"
              >
                <Mic className="w-5 h-5" />
              </button>
              <button
                type="submit"
                disabled={!input.trim() || isLoading}
                className="btn-primary p-2"
                title="Send"
              >
                {isLoading ? (
                  <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                ) : (
                  <Send className="w-5 h-5" />
                )}
              </button>
            </div>
          </div>

          {showAttachments && (
            <div className="flex items-center gap-2 pt-2 border-t border-border">
              <span className="text-xs text-text-muted">Attachments: Not implemented yet</span>
            </div>
          )}
        </form>
      </div>
    </div>
  )
}

const MessageBubble = ({ message, isLast }: { message: Message; isLast: boolean }) => {
  const [copied, setCopied] = useState(false)

  const copyContent = () => {
    navigator.clipboard.writeText(message.content)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  const formatContent = (content: string) => {
    // Simple markdown-like formatting
    return content
      .split('\n')
      .map(line => {
        if (line.startsWith('```')) return <div key={line} className="my-2" />
        if (line.startsWith('```')) return <pre key={line}><code>{line.slice(3)}</code></pre>
        if (line.startsWith('`') && line.endsWith('`')) return <code key={line} className="px-1.5 py-0.5 bg-bg-tertiary rounded">{line.slice(1, -1)}</code>
        return <p key={line} className="whitespace-pre-wrap">{line}</p>
      })
  }

  if (message.role === 'system' || message.role === 'tool') {
    return (
      <div className="message-bubble-system animate-fade-in">
        <div className="flex items-center gap-2">
          <Info className="w-4 h-4" />
          <span>{message.content}</span>
        </div>
      </div>
    )
  }

  const isUser = message.role === 'user'
  const Icon = isUser ? Bot : Bot

  return (
    <div className={`flex gap-3 animate-fade-in ${isUser ? 'flex-row-reverse' : ''}`}>
      {!isUser && (
        <div className="w-8 h-8 rounded-full bg-accent-light flex items-center justify-center flex-shrink-0 mt-1">
          <Bot className="w-4 h-4 text-accent" />
        </div>
      )}
      <div className={`max-w-[85%] ${isUser ? 'text-right' : ''}`}>
        <div className={`message-bubble ${isUser ? 'message-bubble-user' : 'message-bubble-assistant'} inline-block`}>
          <div className="prose prose-sm max-w-none">
            {formatContent(message.content)}
          </div>
          
          {message.metadata?.toolCalls && message.metadata.toolCalls.length > 0 && (
            <div className="mt-2 space-y-1">
              {message.metadata.toolCalls.map(tc => (
                <div key={tc.id} className="text-xs bg-bg-tertiary rounded p-2 font-mono text-text-tertiary">
                  <div className="font-medium text-text-secondary">{tc.name}</div>
                  <div className="text-text-muted">{JSON.stringify(tc.arguments, null, 2)}</div>
                  {tc.result && <div className="text-success-text mt-1">✓ Completed</div>}
                </div>
              ))}
            </div>
          )}

          <div className="flex items-center gap-2 mt-2 opacity-0 group-hover:opacity-100 transition-opacity">
            <span className="text-xs text-text-muted font-mono">{formatTime(message.timestamp)}</span>
            {message.metadata?.model && (
              <span className="badge badge-primary text-xs">{message.metadata.model}</span>
            )}
            {message.metadata?.tokens && (
              <span className="text-xs text-text-muted">{message.metadata.tokens} tokens</span>
            )}
            <button
              onClick={copyContent}
              className="btn-ghost btn-sm p-1.5 text-text-muted hover:text-text-primary"
              title={copied ? 'Copied!' : 'Copy'}
            >
              {copied ? <CheckCircle className="w-4 h-4 text-success" /> : <Copy className="w-4 h-4" />}
            </button>
          </div>
        </div>
      </div>
      {isUser && (
        <div className="w-8 h-8 rounded-full bg-text-tertiary flex items-center justify-center flex-shrink-0 mt-1">
          <Command className="w-4 h-4 text-white" />
        </div>
      )}
    </div>
  )
}

// Main App Component
export default function App() {
  const [activeTab, setActiveTab] = useState('chats')
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [currentConversationId, setCurrentConversationId] = useState<string | null>(null)
  const [sidebarWidth, setSidebarWidth] = useState(280)
  const [selectedProvider, setSelectedProvider] = useState('openrouter')
  const [selectedModel, setSelectedModel] = useState('anthropic/claude-3.5-sonnet')
  const [isLoading, setIsLoading] = useState(false)
  const [theme, setTheme] = useState<'light' | 'dark' | 'system'>('system')

  const queryClient = useQueryClient()

  // Fetch data
  const { data: providers = [] } = useQuery({ queryKey: ['providers'], queryFn: api.getProviders })
  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: api.getSettings })

  // Load conversations on mount
  useEffect(() => {
    api.getConversations().then(setConversations)
  }, [])

  // Update selected model when provider changes
  useEffect(() => {
    const provider = providers.find(p => p.id === selectedProvider)
    if (provider && provider.defaultModel) {
      setSelectedModel(provider.defaultModel)
    }
  }, [selectedProvider, providers])

  // Handle theme
  useEffect(() => {
    const root = document.documentElement
    if (theme === 'dark' || (theme === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
      root.classList.add('dark')
    } else {
      root.classList.remove('dark')
    }
  }, [theme])

  const currentConversation = conversations.find(c => c.id === currentConversationId) || null

  const handleNewChat = async () => {
    const newConv = await api.createConversation()
    setConversations(prev => [newConv, ...prev])
    setCurrentConversationId(newConv.id)
    setActiveTab('chats')
  }

  const handleSendMessage = async (content: string) => {
    if (!currentConversationId) return
    
    setIsLoading(true)
    
    // Add user message immediately
    const userMsg: Message = {
      id: `msg-${Date.now()}`,
      role: 'user',
      content,
      timestamp: new Date(),
    }
    
    setConversations(prev => prev.map(c => 
      c.id === currentConversationId 
        ? { ...c, messages: [...c.messages, userMsg], updatedAt: new Date() }
        : c
    ))

    try {
      const response = await api.sendMessage(currentConversationId, content, selectedModel)
      
      setConversations(prev => prev.map(c => 
        c.id === currentConversationId 
          ? { ...c, messages: [...c.messages, response], updatedAt: new Date() }
          : c
      ))
    } catch (error) {
      toast.error('Failed to send message')
    } finally {
      setIsLoading(false)
    }
  }

  const handleDeleteConversation = (id: string) => {
    setConversations(prev => prev.filter(c => c.id !== id))
    if (currentConversationId === id) {
      setCurrentConversationId(null)
    }
    api.deleteConversation(id)
  }

  return (
    <div className="flex h-screen bg-bg-primary">
      <Sidebar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        conversations={conversations}
        onNewChat={handleNewChat}
        onDeleteConversation={handleDeleteConversation}
        sidebarWidth={sidebarWidth}
        onSidebarResize={setSidebarWidth}
      />
      
      <div className="flex-1 flex flex-col min-w-0">
        <ChatArea
          conversation={currentConversation}
          onSendMessage={handleSendMessage}
          isLoading={isLoading}
          providers={providers}
          selectedProvider={selectedProvider}
          selectedModel={selectedModel}
          onProviderChange={setSelectedProvider}
          onModelChange={setSelectedModel}
        />
      </div>
    </div>
  )
}

// Utility functions
function formatRelativeTime(date: Date): string {
  const now = new Date()
  const diff = now.getTime() - new Date(date).getTime()
  const minutes = Math.floor(diff / 60000)
  const hours = Math.floor(diff / 3600000)
  const days = Math.floor(diff / 86400000)

  if (minutes < 1) return 'Just now'
  if (minutes < 60) return `${minutes}m ago`
  if (hours < 24) return `${hours}h ago`
  if (days < 7) return `${days}d ago`
  return new Date(date).toLocaleDateString()
}

function formatTime(date: Date): string {
  return new Date(date).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}