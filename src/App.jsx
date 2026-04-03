import { useEffect, useMemo, useRef, useState } from 'react';
import axios from 'axios';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import ReactECharts from 'echarts-for-react';
import './App.css';

const API_BASE = 'http://127.0.0.1:8000';
const AUTH_STORAGE_KEY = 'chat-medical-auth';
const ENABLE_AUTO_LOGIN_RESTORE = false;
const T = {
  patient: '\u60a3\u8005',
  doctor: '\u533b\u751f',
  admin: '\u7ba1\u7406\u5458',
  waiting: '\u5f85\u63a5\u8bca',
  in_progress: '\u63a5\u8bca\u4e2d',
  completed: '\u5df2\u5b8c\u6210',
  cancelled: '\u5df2\u53d6\u6d88',
  system: '\u7cfb\u7edf',
  ai: 'AI \u52a9\u624b',
  hello: '\u60a8\u597d\uff0c\u6211\u662f AI \u9884\u95ee\u8bca\u52a9\u624b\u3002\u8bf7\u544a\u8bc9\u6211\u8fd9\u6b21\u6700\u56f0\u6270\u60a8\u7684\u75c7\u72b6\u3001\u6301\u7eed\u65f6\u95f4\uff0c\u4ee5\u53ca\u662f\u5426\u6709\u53d1\u70ed\u3001\u54b3\u55fd\u3001\u80f8\u95f7\u7b49\u60c5\u51b5\u3002',
};

const api = axios.create({ baseURL: API_BASE });

const roleLabelMap = {
  patient: T.patient,
  doctor: T.doctor,
  admin: T.admin,
};

const statusLabelMap = {
  waiting: T.waiting,
  in_progress: T.in_progress,
  completed: T.completed,
  cancelled: T.cancelled,
};

const setToken = (token) => {
  if (token) api.defaults.headers.common.Authorization = `Bearer ${token}`;
  else delete api.defaults.headers.common.Authorization;
};

const loadStoredAuth = () => {
  const raw = localStorage.getItem(AUTH_STORAGE_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    if (parsed?.token) {
      setToken(parsed.token);
      return parsed;
    }
  } catch (error) {
    console.error('auth parse failed', error);
  }
  localStorage.removeItem(AUTH_STORAGE_KEY);
  return null;
};

const persistAuth = (payload) => {
  localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(payload));
  setToken(payload.token);
};

const clearAuth = () => {
  localStorage.removeItem(AUTH_STORAGE_KEY);
  setToken(null);
};

const formatDateTime = (value) => (!value ? '\u6682\u65e0' : new Date(value).toLocaleString());

const escapeHtml = (value) => (value || '').replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');

const buildMedicalRecordPrintHtml = (record) => {
  const recordFields = record?.record_fields || {};
  const sections = [
    ['主诉', recordFields.chief_complaint || record?.chief_complaint || '暂无'],
    ['现病史', recordFields.present_illness || record?.present_illness || '暂无'],
    ['既往史', recordFields.past_history || record?.past_history || '暂无'],
    ['过敏史', recordFields.allergy_history || '暂无'],
    ['初步诊断', recordFields.diagnosis_opinion || record?.diagnosis_result || '暂无'],
    ['处理意见', recordFields.handling_opinion || record?.treatment_plan || '暂无'],
  ];
  const infoRows = [
    ['患者姓名', record?.patient_name || '未登记'],
    ['接诊医生', record?.doctor_name || '未分配'],
    ['会话编号', record?.consultation_no || `#${record?.consultation_id || ''}`],
    ['分诊等级', record?.triage_label || '一般'],
    ['病历编号', `#${record?.id || ''}`],
    ['生成时间', formatDateTime(record?.created_at)],
  ];
  return `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>门诊病历打印</title>
  <style>
    * { box-sizing: border-box; }
    body { font-family: "SimSun", "Songti SC", "Microsoft YaHei", serif; margin: 0; background: #f5f6f7; color: #111827; }
    .sheet { width: 210mm; min-height: 297mm; margin: 0 auto; padding: 16mm 14mm 18mm; background: #fff; }
    .header { text-align: center; border-bottom: 2px solid #111827; padding-bottom: 10px; margin-bottom: 12px; }
    .header .sub { font-size: 13px; letter-spacing: 2px; color: #4b5563; margin-bottom: 6px; }
    .header h1 { margin: 0; font-size: 28px; letter-spacing: 4px; }
    .header .title-en { margin-top: 6px; font-size: 12px; color: #6b7280; }
    .info-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); border-top: 1px solid #9ca3af; border-left: 1px solid #9ca3af; margin-bottom: 14px; }
    .info-cell { min-height: 54px; padding: 10px 12px; border-right: 1px solid #9ca3af; border-bottom: 1px solid #9ca3af; }
    .info-label { font-size: 12px; color: #6b7280; margin-bottom: 6px; }
    .info-value { font-size: 14px; font-weight: 600; }
    .section { border: 1px solid #9ca3af; margin-top: -1px; }
    .section-head { padding: 8px 12px; border-bottom: 1px solid #9ca3af; background: #f9fafb; font-size: 14px; font-weight: 700; }
    .section-body { padding: 12px 14px; min-height: 72px; line-height: 1.9; white-space: pre-wrap; }
    .footer-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px; margin-top: 22px; }
    .sign-box { padding-top: 18px; border-top: 1px solid #9ca3af; font-size: 14px; }
    .print-meta { margin-top: 12px; text-align: right; color: #6b7280; font-size: 12px; }
    .note { margin-top: 20px; padding-top: 12px; border-top: 1px dashed #c7cdd4; font-size: 12px; line-height: 1.8; color: #4b5563; }
    @page { size: A4; margin: 10mm; }
  </style>
</head>
<body>
  <div class="sheet">
    <div class="header">
      <div class="sub">智能医疗问诊辅助系统演示版</div>
      <h1>门 诊 病 历 单</h1>
      <div class="title-en">Outpatient Medical Record</div>
    </div>
    <div class="info-grid">
      ${infoRows.map(([label, value]) => `<div class="info-cell"><div class="info-label">${escapeHtml(label)}</div><div class="info-value">${escapeHtml(value)}</div></div>`).join('')}
    </div>
    ${sections.map(([label, value]) => `<div class="section"><div class="section-head">${escapeHtml(label)}</div><div class="section-body">${escapeHtml(value)}</div></div>`).join('')}
    <div class="footer-grid">
      <div class="sign-box">接诊医生签名：${escapeHtml(record?.doctor_name || '')}</div>
      <div class="sign-box">病历审核：________________</div>
      <div class="sign-box">患者确认：________________</div>
    </div>
    <div class="print-meta">打印时间：${escapeHtml(formatDateTime(new Date().toISOString()))}</div>
    <div class="note">
      说明：本病历由大模型辅助生成结构化内容，供毕业设计演示与医生工作站功能展示使用。正式诊疗请结合线下查体、检查结果及医生专业判断。
    </div>
  </div>
</body>
</html>`;
};

const printMedicalRecord = (record) => {
  const printWindow = window.open('', '_blank', 'noopener,noreferrer,width=960,height=720');
  if (!printWindow) return;
  printWindow.document.open();
  printWindow.document.write(buildMedicalRecordPrintHtml(record));
  printWindow.document.close();
  printWindow.focus();
  window.setTimeout(() => {
    printWindow.print();
  }, 300);
};

const MessageMarkdown = ({ content }) => (
  <div className="markdown-body">
    <ReactMarkdown remarkPlugins={[remarkGfm]}>{content || ''}</ReactMarkdown>
  </div>
);

function App() {
  const [currentUser, setCurrentUser] = useState(null);
  const [authReady, setAuthReady] = useState(false);

  useEffect(() => {
    const interceptor = api.interceptors.response.use(
      (response) => response,
      (error) => {
        if (error.response?.status === 401) {
          clearAuth();
          setCurrentUser(null);
        }
        return Promise.reject(error);
      },
    );
    return () => api.interceptors.response.eject(interceptor);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const bootstrapAuth = async () => {
      if (!ENABLE_AUTO_LOGIN_RESTORE) {
        clearAuth();
        if (!cancelled) setAuthReady(true);
        return;
      }
      const stored = loadStoredAuth();
      if (!stored) {
        if (!cancelled) setAuthReady(true);
        return;
      }
      try {
        const response = await api.get('/auth/me');
        if (!cancelled) setCurrentUser({ ...stored, ...response.data, token: stored.token });
      } catch (error) {
        clearAuth();
        if (!cancelled) setCurrentUser(null);
      } finally {
        if (!cancelled) setAuthReady(true);
      }
    };
    bootstrapAuth();
    return () => { cancelled = true; };
  }, []);

  if (!authReady) {
    return (
      <div className="auth-shell">
        <div className="auth-panel">
          <div className="brand-mark">GreenHealth</div>
          <p className="auth-subtitle">{'\u6b63\u5728\u9a8c\u8bc1\u767b\u5f55\u72b6\u6001...'}</p>
        </div>
      </div>
    );
  }

  if (!currentUser) {
    return <AuthView onLoginSuccess={(payload) => { persistAuth(payload); setCurrentUser(payload); }} />;
  }
  return <MainLayout user={currentUser} onLogout={() => { clearAuth(); setCurrentUser(null); }} />;
}

const createAuthForm = (role = 'patient') => ({
  username: role === 'admin' ? 'boss' : '',
  password: role === 'admin' ? '123456' : '',
  gender: 'unknown',
  birthday: '',
  blood_type: 'unknown',
  allergies: '',
  chronic_history: '',
  occupation: '',
  title: role === 'doctor' ? '住院医师' : '',
  department_id: '',
  expertise: '',
  profile: '',
  license_no: '',
});

function AuthView({ onLoginSuccess }) {
  const [entryRole, setEntryRole] = useState('patient');
  const [isRegister, setIsRegister] = useState(false);
  const [formData, setFormData] = useState(createAuthForm('patient'));
  const [departments, setDepartments] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const isAdminEntry = entryRole === 'admin';
  const roleSummaries = {
    patient: {
      badge: '患者服务入口',
      title: '智能预问诊与个人健康管理',
      description: '支持症状自查、多轮问诊、健康指标录入和病历回看，适合在答辩中展示患者侧完整闭环。',
      highlights: ['AI 预问诊引导', '健康指标趋势图', '病历与报告留存'],
    },
    doctor: {
      badge: '医生工作入口',
      title: '接诊工作台与 SOAP 病历生成',
      description: '聚焦候诊队列、三方问诊、辅助决策和结构化病历，贴近临床工作站的操作流程。',
      highlights: ['候诊队列与分诊', 'SOAP 结构化生成', '辅助诊断与处方提示'],
    },
    admin: {
      badge: '管理中心入口',
      title: '系统数据治理与模型配置',
      description: '用于维护后台数据中心、知识库与 Prompt 模板，答辩时可直观展示系统管理能力。',
      highlights: ['后台数据可视化 CRUD', '知识库与 Prompt 配置', '仅管理员独立访问'],
    },
  };
  const currentSummary = roleSummaries[entryRole];

  useEffect(() => {
    api.get('/public/departments')
      .then((response) => setDepartments(response.data || []))
      .catch((error) => console.error(error));
  }, []);

  const switchEntry = (role) => {
    setEntryRole(role);
    setIsRegister(false);
    setError('');
    setFormData(createAuthForm(role));
  };

  const updateField = (field, value) => setFormData((current) => ({ ...current, [field]: value }));

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    if (!formData.username.trim() || !formData.password.trim()) {
      setError('请输入账号和密码');
      return;
    }
    setLoading(true);
    try {
      if (isAdminEntry) {
        const response = await api.post('/admin/login', { username: formData.username, password: formData.password });
        onLoginSuccess(response.data);
      } else if (isRegister) {
        await api.post('/auth/register', {
          ...formData,
          role: entryRole,
          department_id: formData.department_id ? Number(formData.department_id) : null,
        });
        alert(`${roleLabelMap[entryRole]}注册成功，请使用新账号登录。`);
        setIsRegister(false);
        setFormData(createAuthForm(entryRole));
      } else {
        const response = await api.post('/auth/login', {
          username: formData.username,
          password: formData.password,
          role: entryRole,
        });
        onLoginSuccess(response.data);
      }
    } catch (error) {
      setError(error.response?.data?.detail || '请求失败，请检查后端服务。');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-shell">
      <div className="auth-home">
        <section className="auth-hero">
          <div className="auth-hero-top">
            <div className="brand-mark">GreenHealth HIS</div>
            <div className="auth-hero-badge">门诊演示首页</div>
          </div>
          <div className="auth-hero-content">
            <div className="auth-kicker">智慧医疗问诊辅助平台</div>
            <h1 className="auth-hero-title">基于大模型的智能医疗问诊辅助系统</h1>
            <p className="auth-hero-subtitle">
              面向毕业设计答辩场景，整合患者预问诊、医生工作台、SOAP 病历生成与后台数据中心，
              展示一个从问诊到病历再到管理配置的完整医疗信息化流程。
            </p>
          </div>
          <div className="auth-hero-stats">
            <div className="auth-stat-card">
              <span>部署模型</span>
              <strong>Qwen3 1.7B</strong>
            </div>
            <div className="auth-stat-card">
              <span>后端接口</span>
              <strong>FastAPI + MySQL</strong>
            </div>
            <div className="auth-stat-card">
              <span>演示亮点</span>
              <strong>问诊 + SOAP + 数据中心</strong>
            </div>
          </div>
          <div className="auth-scene-card">
            <div className="auth-scene-head">
              <span className="auth-scene-badge">{currentSummary.badge}</span>
              <span className="auth-scene-mode">{isRegister ? '注册模式' : '登录模式'}</span>
            </div>
            <h3>{currentSummary.title}</h3>
            <p>{currentSummary.description}</p>
            <div className="auth-feature-list">
              {currentSummary.highlights.map((item) => (
                <div key={item} className="auth-feature-item">{item}</div>
              ))}
            </div>
          </div>
        </section>

        <section className="auth-panel auth-panel-wide auth-console">
          <div className="auth-console-head">
            <div>
              <div className="auth-console-label">统一登录门户</div>
              <h2>{isAdminEntry ? '管理员入口' : isRegister ? `${roleLabelMap[entryRole]}注册` : `${roleLabelMap[entryRole]}登录`}</h2>
              <p className="auth-subtitle">{isAdminEntry ? '仅 boss 可进入后台数据中心与系统配置。' : '请选择角色后进入对应工作界面，角色边界清晰，适合答辩展示。'}</p>
            </div>
            <div className="auth-console-meta">
              <span>院内演示环境</span>
              <strong>Online</strong>
            </div>
          </div>

          <div className="auth-role-tabs">
            <button type="button" className={`auth-role-tab ${entryRole === 'patient' ? 'active' : ''}`} onClick={() => switchEntry('patient')}>
              <span className="auth-role-title">我是患者</span>
              <span className="auth-role-desc">进入预问诊与健康档案</span>
            </button>
            <button type="button" className={`auth-role-tab ${entryRole === 'doctor' ? 'active' : ''}`} onClick={() => switchEntry('doctor')}>
              <span className="auth-role-title">我是医生</span>
              <span className="auth-role-desc">进入工作台与 SOAP 病历</span>
            </button>
            <button type="button" className={`auth-role-tab ${entryRole === 'admin' ? 'active' : ''}`} onClick={() => switchEntry('admin')}>
              <span className="auth-role-title">管理员入口</span>
              <span className="auth-role-desc">仅后台数据中心与配置</span>
            </button>
          </div>

          <form className="auth-form" onSubmit={handleSubmit}>
            <div className="auth-grid">
              <input className="auth-input" type="text" placeholder={'请输入账号'} value={formData.username} onChange={(event) => updateField('username', event.target.value)} />
              <input className="auth-input" type="password" placeholder={'请输入密码'} value={formData.password} onChange={(event) => updateField('password', event.target.value)} />
            </div>
            {isRegister && entryRole === 'patient' ? (
              <div className="auth-grid auth-grid-detail">
                <select className="auth-input" value={formData.gender} onChange={(event) => updateField('gender', event.target.value)}>
                  <option value="unknown">{'性别未说明'}</option>
                  <option value="male">{'男'}</option>
                  <option value="female">{'女'}</option>
                  <option value="other">{'其他'}</option>
                </select>
                <input className="auth-input" type="date" value={formData.birthday} onChange={(event) => updateField('birthday', event.target.value)} />
                <select className="auth-input" value={formData.blood_type} onChange={(event) => updateField('blood_type', event.target.value)}>
                  <option value="unknown">{'血型未说明'}</option>
                  <option value="A">A</option>
                  <option value="B">B</option>
                  <option value="AB">AB</option>
                  <option value="O">O</option>
                </select>
                <input className="auth-input" type="text" placeholder={'职业'} value={formData.occupation} onChange={(event) => updateField('occupation', event.target.value)} />
                <textarea className="auth-textarea-wide" rows={3} placeholder={'过敏史'} value={formData.allergies} onChange={(event) => updateField('allergies', event.target.value)} />
                <textarea className="auth-textarea-wide" rows={3} placeholder={'基础病 / 慢病史'} value={formData.chronic_history} onChange={(event) => updateField('chronic_history', event.target.value)} />
              </div>
            ) : null}
            {isRegister && entryRole === 'doctor' ? (
              <div className="auth-grid auth-grid-detail">
                <input className="auth-input" type="text" placeholder={'职称'} value={formData.title} onChange={(event) => updateField('title', event.target.value)} />
                <select className="auth-input" value={formData.department_id} onChange={(event) => updateField('department_id', event.target.value)}>
                  <option value="">{'选择科室'}</option>
                  {departments.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
                <input className="auth-input" type="text" placeholder={'执业证号'} value={formData.license_no} onChange={(event) => updateField('license_no', event.target.value)} />
                <div className="auth-inline-tip">建议答辩演示填写真实风格的科室、职称与执业编号</div>
                <textarea className="auth-textarea-wide" rows={3} placeholder={'擅长领域'} value={formData.expertise} onChange={(event) => updateField('expertise', event.target.value)} />
                <textarea className="auth-textarea-wide" rows={4} placeholder={'医生简介'} value={formData.profile} onChange={(event) => updateField('profile', event.target.value)} />
              </div>
            ) : null}
            {isAdminEntry ? <div className="muted-text auth-admin-tip">{'演示管理员账号：boss / 123456'}</div> : null}
            {error ? <div className="form-error">{error}</div> : null}
            <button className="primary-btn wide-btn auth-submit-btn" type="submit" disabled={loading}>
              {loading ? '处理中...' : isAdminEntry ? '进入后台管理中心' : isRegister ? `完成${roleLabelMap[entryRole]}注册` : `进入${roleLabelMap[entryRole]}系统`}
            </button>
          </form>

          {!isAdminEntry ? (
            <div className="auth-toggle auth-footer">
              {isRegister ? '已有账号？' : `还没有${roleLabelMap[entryRole]}账号？`}
              <button type="button" className="link-btn" onClick={() => { setIsRegister((value) => !value); setError(''); }}>
                {isRegister ? '去登录' : '去注册'}
              </button>
            </div>
          ) : null}
        </section>
      </div>
    </div>
  );
}

function MainLayout({ user, onLogout }) {
  const defaultTab = user.role === 'admin' ? 'adminData' : user.role === 'doctor' ? 'doctorDesk' : 'chat';
  const [activeTab, setActiveTab] = useState(defaultTab);
  const navItems = user.role === 'admin'
    ? [
        { key: 'adminData', label: '后台数据中心' },
        { key: 'adminConfig', label: '知识库与模型' },
      ]
    : user.role === 'doctor'
      ? [
          { key: 'doctorDesk', label: '医生工作台' },
          { key: 'profile', label: '我的档案' },
          { key: 'medicine', label: '药品中心' },
        ]
      : [
          { key: 'chat', label: '智能问诊' },
          { key: 'record', label: '健康档案' },
          { key: 'profile', label: '我的档案' },
          { key: 'medicine', label: '药品中心' },
        ];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <div className="brand-mark">GreenHealth</div>
          <div className="brand-caption">{'AI 医疗辅助平台'}</div>
        </div>
        <div className="nav-group">
          {navItems.map((item) => (
            <button key={item.key} type="button" className={`nav-item ${activeTab === item.key ? 'active' : ''}`} onClick={() => setActiveTab(item.key)}>
              {item.label}
            </button>
          ))}
        </div>
        <div className="user-card">
          <div className="avatar-chip">{user.role === 'patient' ? '患' : user.role === 'admin' ? '管' : '医'}</div>
          <div className="user-meta">
            <div className="user-name">{user.username}</div>
            <div className="user-role">{roleLabelMap[user.role] || user.role}</div>
          </div>
          <button type="button" className="ghost-btn" onClick={onLogout}>{'退出'}</button>
        </div>
      </aside>
      <main className="main-shell">
        <header className="topbar">
          <div>
            <div className="page-title">{'基于大模型的智能医疗问诊辅助系统'}</div>
            <div className="page-subtitle">{'本地模型：Qwen3:1.7b · 接口：FastAPI + MySQL'}</div>
          </div>
          <div className="online-badge">{'服务在线'}</div>
        </header>
        <section className="content-shell">
          {activeTab === 'chat' ? <PatientChatView user={user} /> : null}
          {activeTab === 'record' ? <HealthRecordView user={user} /> : null}
          {activeTab === 'profile' ? <ProfileView user={user} /> : null}
          {activeTab === 'adminData' ? <AdminDataCenter user={user} /> : null}
          {activeTab === 'adminConfig' ? <AdminConfigView user={user} /> : null}
          {activeTab === 'medicine' ? <MedicineView canManage={user.role === 'doctor'} /> : null}
          {activeTab === 'doctorDesk' ? <DoctorWorkspace user={user} /> : null}
        </section>
      </main>
    </div>
  );
}

function PatientChatView({ user }) {
  const [sessions, setSessions] = useState([]);
  const [currentSessionId, setCurrentSessionId] = useState(null);
  const [messages, setMessages] = useState([{ id: 'greeting', role: 'ai', content: T.hello, sender_name: T.ai }]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const chatEndRef = useRef(null);

  const fetchSessions = async () => {
    const response = await api.get('/sessions');
    setSessions(response.data);
  };

  const loadHistory = async (sessionId) => {
    setCurrentSessionId(sessionId);
    setLoading(true);
    try {
      const response = await api.get(`/history/${sessionId}`);
      setMessages(response.data.length ? response.data : [{ id: 'greeting', role: 'ai', content: T.hello, sender_name: T.ai }]);
    } finally {
      setLoading(false);
    }
  };

  const handleSend = async () => {
    if (!input.trim()) return;
    const text = input.trim();
    const optimistic = [...messages, { id: `temp-${Date.now()}`, role: 'patient', content: text, sender_name: T.patient }];
    setMessages(optimistic);
    setInput('');
    setLoading(true);
    try {
      const response = await api.post('/ask', { text, session_id: currentSessionId, user_id: user.user_id });
      const historyResponse = await api.get(`/history/${response.data.session_id}`);
      setCurrentSessionId(response.data.session_id);
      setMessages(historyResponse.data);
      await fetchSessions();
    } catch (error) {
      setMessages([...optimistic, { id: `error-${Date.now()}`, role: 'system', content: '\u53d1\u9001\u5931\u8d25\uff0c\u8bf7\u7a0d\u540e\u518d\u8bd5\u3002', sender_name: T.system }]);
    } finally {
      setLoading(false);
    }
  };

  const generateReport = async () => {
    if (!currentSessionId) {
      alert('\u8bf7\u5148\u5f00\u59cb\u4e00\u6bb5\u95ee\u8bca\u5bf9\u8bdd\u3002');
      return;
    }
    setLoading(true);
    try {
      await api.post(`/report/generate/${currentSessionId}`);
      alert('\u75c5\u5386\u5df2\u751f\u6210\uff0c\u8bf7\u5230\u5065\u5eb7\u6863\u6848\u67e5\u770b\u3002');
    } catch (error) {
      alert(error.response?.data?.detail || '\u75c5\u5386\u751f\u6210\u5931\u8d25');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSessions().catch((error) => console.error(error));
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  return (
    <div className="workspace-grid two-col">
      <aside className="panel session-panel">
        <button type="button" className="primary-btn wide-btn" onClick={() => { setCurrentSessionId(null); setMessages([{ id: 'greeting', role: 'ai', content: T.hello, sender_name: T.ai }]); }}>
          {'+ \u65b0\u5efa\u95ee\u8bca'}
        </button>
        <button type="button" className="secondary-btn wide-btn" onClick={generateReport}>{'\u751f\u6210\u75c5\u5386'}</button>
        <div className="session-list">
          {sessions.map((session) => (
            <button key={session.id} type="button" className={`session-item ${currentSessionId === session.id ? 'active' : ''}`} onClick={() => loadHistory(session.id)}>
              <div className="session-title">{session.title}</div>
              <div className="session-meta">
                <span>{statusLabelMap[session.status] || session.status}</span>
                <span>{session.triage_label}</span>
              </div>
            </button>
          ))}
        </div>
      </aside>
      <section className="panel chat-panel">
        <div className="panel-header">
          <div>
            <h3>{'\u60a3\u8005\u95ee\u8bca\u5bf9\u8bdd'}</h3>
            <p>{'AI \u4f1a\u5148\u8fdb\u884c\u9884\u95ee\u8bca\uff0c\u5e76\u5c06\u4f1a\u8bdd\u81ea\u52a8\u653e\u5165\u533b\u751f\u5019\u8bca\u961f\u5217\u3002'}</p>
          </div>
        </div>
        <MessageList messages={messages} loading={loading} chatEndRef={chatEndRef} />
        <div className="composer">
          <textarea
            value={input}
            placeholder={'\u8bf7\u8f93\u5165\u75c7\u72b6\u63cf\u8ff0\uff0c\u4f8b\u5982\uff1a\u53d1\u70ed 2 \u5929\uff0c\u5589\u54bd\u75db\uff0c\u5076\u5c14\u5e72\u54b3\u3002'}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                handleSend();
              }
            }}
          />
          <button type="button" className="primary-btn" onClick={handleSend}>{'\u53d1\u9001'}</button>
        </div>
      </section>
    </div>
  );
}

function HealthRecordView({ user }) {
  const [dashboard, setDashboard] = useState(null);
  const [reports, setReports] = useState([]);
  const [selectedReport, setSelectedReport] = useState(null);
  const [form, setForm] = useState({ metric: '\u4f53\u6e29', value: '' });
  const [chartMetric, setChartMetric] = useState('\u4f53\u6e29');
  const [chartData, setChartData] = useState([]);
  const metricUnits = { '\u4f53\u6e29': '\u2103', '\u5fc3\u7387': 'bpm', '\u4f53\u91cd': 'kg' };

  const fetchDashboard = async () => {
    const [dashboardResponse, reportsResponse] = await Promise.all([
      api.get('/health/dashboard', { params: { user_id: user.user_id } }),
      api.get('/reports', { params: { user_id: user.user_id } }),
    ]);
    setDashboard(dashboardResponse.data);
    setReports(reportsResponse.data);
  };

  const fetchHistory = async (metric) => {
    const response = await api.get('/health/history', { params: { user_id: user.user_id, metric } });
    setChartData(response.data);
  };

  useEffect(() => {
    fetchDashboard().catch((error) => console.error(error));
  }, []);

  useEffect(() => {
    fetchHistory(chartMetric).catch((error) => console.error(error));
  }, [chartMetric]);

  const chartOption = useMemo(() => ({
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: chartData.map((item) => item.date) },
    yAxis: { type: 'value', scale: true },
    series: [{ type: 'line', smooth: true, data: chartData.map((item) => item.value), areaStyle: {} }],
  }), [chartData]);

  if (!dashboard) return <div className="panel empty-state">{'\u6b63\u5728\u52a0\u8f7d\u5065\u5eb7\u6863\u6848...'}</div>;

  return (
    <div className="stack-layout">
      <div className="panel">
        <div className="panel-header compact"><h3>{'\u5065\u5eb7\u6307\u6807\u5f55\u5165'}</h3></div>
        <div className="metric-form">
          <select value={form.metric} onChange={(event) => setForm({ ...form, metric: event.target.value })}>
            <option value={'\u4f53\u6e29'}>{'\u4f53\u6e29'}</option>
            <option value={'\u5fc3\u7387'}>{'\u5fc3\u7387'}</option>
            <option value={'\u4f53\u91cd'}>{'\u4f53\u91cd'}</option>
          </select>
          <input type="number" placeholder={'\u8bf7\u8f93\u5165\u6570\u503c'} value={form.value} onChange={(event) => setForm({ ...form, value: event.target.value })} />
          <button type="button" className="primary-btn" onClick={async () => {
            if (!form.value) return;
            await api.post('/health/add', { user_id: user.user_id, metric_name: form.metric, value: Number(form.value), unit: metricUnits[form.metric] });
            setForm((current) => ({ ...current, value: '' }));
            await fetchDashboard();
            await fetchHistory(chartMetric);
          }}>{'\u4fdd\u5b58\u8bb0\u5f55'}</button>
        </div>
      </div>
      <div className="stats-grid">
        {['\u5fc3\u7387', '\u4f53\u6e29', '\u4f53\u91cd'].map((metric) => (
          <div key={metric} className="panel stat-card">
            <div className="stat-label">{metric}</div>
            <div className="stat-value">{dashboard[metric]?.value} {dashboard[metric]?.unit}</div>
            <div className={`status-pill ${dashboard[metric]?.status === '\u6b63\u5e38' ? 'ok' : 'warn'}`}>{dashboard[metric]?.status}</div>
            <div className="muted-text">{formatDateTime(dashboard[metric]?.date)}</div>
          </div>
        ))}
      </div>
      <div className="panel">
        <div className="panel-header">
          <div>
            <h3>{'\u5065\u5eb7\u8d8b\u52bf\u56fe'}</h3>
            <p>{'\u67e5\u770b\u4f53\u6e29\u3001\u5fc3\u7387\u3001\u4f53\u91cd\u7684\u5386\u53f2\u53d8\u5316\u3002'}</p>
          </div>
          <div className="tab-row">
            {['\u4f53\u6e29', '\u5fc3\u7387', '\u4f53\u91cd'].map((metric) => (
              <button key={metric} type="button" className={`tab-btn ${chartMetric === metric ? 'active' : ''}`} onClick={() => setChartMetric(metric)}>{metric}</button>
            ))}
          </div>
        </div>
        {chartData.length > 0 ? <ReactECharts option={chartOption} style={{ height: 320 }} /> : <div className="empty-state">{'\u6682\u65e0\u8d8b\u52bf\u6570\u636e'}</div>}
      </div>
      <div className="panel">
        <div className="panel-header compact"><h3>{'\u7535\u5b50\u75c5\u5386'}</h3></div>
        <div className="report-list">
          {reports.length === 0 ? <div className="empty-state">{'\u8fd8\u6ca1\u6709\u751f\u6210\u75c5\u5386\u3002'}</div> : null}
          {reports.map((report) => (
            <button key={report.id} type="button" className="report-item" onClick={() => setSelectedReport(report)}>
              <div>
                <div className="report-title">{`\u75c5\u5386 #${report.id}`}</div>
                <div className="muted-text">{formatDateTime(report.created_at)}</div>
              </div>
              <span>{'\u67e5\u770b\u8be6\u60c5'}</span>
            </button>
          ))}
        </div>
      </div>
      {selectedReport ? <Modal title={`\u75c5\u5386\u8be6\u60c5 #${selectedReport.id}`} onClose={() => setSelectedReport(null)}><MessageMarkdown content={selectedReport.full_report} /></Modal> : null}
    </div>
  );
}

function MedicineView({ canManage }) {
  const [medicines, setMedicines] = useState([]);
  const [searchTerm, setSearchTerm] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [editingMedicine, setEditingMedicine] = useState(null);
  const [form, setForm] = useState({ name: '', category: '', price: '', tags: '', description: '' });

  const fetchMedicines = async (query = '') => {
    const response = await api.get('/medicines', { params: query ? { q: query } : {} });
    setMedicines(response.data);
  };

  useEffect(() => {
    fetchMedicines().catch((error) => console.error(error));
  }, []);

  return (
    <div className="stack-layout">
      <div className="panel">
        <div className="panel-header">
          <div>
            <h3>{'\u836f\u54c1\u4e2d\u5fc3'}</h3>
            <p>{'\u652f\u6301\u836f\u54c1\u8bf4\u660e\u68c0\u7d22\uff0c\u533b\u751f\u8d26\u53f7\u53ef\u76f4\u63a5\u7ef4\u62a4\u836f\u54c1\u5e93\u3002'}</p>
          </div>
          <div className="toolbar-row">
            <input value={searchTerm} placeholder={'\u8f93\u5165\u836f\u54c1\u540d\u79f0\u6216\u8bf4\u660e\u4e66\u5173\u952e\u8bcd'} onChange={(event) => setSearchTerm(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') fetchMedicines(searchTerm); }} />
            <button type="button" className="secondary-btn" onClick={() => fetchMedicines(searchTerm)}>{'\u67e5\u8be2'}</button>
            {canManage ? <button type="button" className="primary-btn" onClick={() => { setEditingMedicine(null); setForm({ name: '', category: '', price: '', tags: '', description: '' }); setShowForm(true); }}>{'\u65b0\u589e\u836f\u54c1'}</button> : null}
          </div>
        </div>
        <div className="medicine-grid">
          {medicines.map((medicine) => (
            <div key={medicine.id} className="panel medicine-card">
              <div className="medicine-head">
                <div>
                  <div className="medicine-name">{medicine.name}</div>
                  <div className="muted-text">{medicine.category || '\u672a\u5206\u7c7b'}</div>
                </div>
                <div className="medicine-price">{`\uffe5${medicine.price}`}</div>
              </div>
              <p className="medicine-desc">{medicine.description || '\u6682\u65e0\u8bf4\u660e'}</p>
              <div className="tag-row">
                {(medicine.tags || '').split(',').map((tag) => tag.trim()).filter(Boolean).map((tag) => (
                  <span key={tag} className="soft-tag">{tag}</span>
                ))}
              </div>
              {canManage ? (
                <div className="inline-actions">
                  <button type="button" className="ghost-btn" onClick={() => { setEditingMedicine(medicine); setForm({ ...medicine, price: medicine.price ?? '' }); setShowForm(true); }}>{'\u7f16\u8f91'}</button>
                  <button type="button" className="danger-btn" onClick={async () => { await api.delete(`/medicines/${medicine.id}`); await fetchMedicines(searchTerm); }}>{'\u5220\u9664'}</button>
                </div>
              ) : null}
            </div>
          ))}
        </div>
      </div>
      {showForm ? (
        <Modal title={editingMedicine ? '\u7f16\u8f91\u836f\u54c1' : '\u65b0\u589e\u836f\u54c1'} onClose={() => setShowForm(false)}>
          <div className="modal-form">
            <input placeholder={'\u836f\u54c1\u540d\u79f0'} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
            <input placeholder={'\u5206\u7c7b'} value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })} />
            <input placeholder={'\u4ef7\u683c'} type="number" value={form.price} onChange={(event) => setForm({ ...form, price: event.target.value })} />
            <input placeholder={'\u6807\u7b7e\uff0c\u591a\u4e2a\u7528\u9017\u53f7\u5206\u9694'} value={form.tags} onChange={(event) => setForm({ ...form, tags: event.target.value })} />
            <textarea placeholder={'\u836f\u54c1\u8bf4\u660e'} value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />
            <button type="button" className="primary-btn" onClick={async () => {
              if (!form.name.trim()) {
                alert('\u8bf7\u8f93\u5165\u836f\u54c1\u540d\u79f0');
                return;
              }
              const payload = { ...form, price: Number(form.price || 0) };
              if (editingMedicine) await api.put(`/medicines/${editingMedicine.id}`, payload);
              else await api.post('/medicines', payload);
              setShowForm(false);
              await fetchMedicines(searchTerm);
            }}>{'\u4fdd\u5b58'}</button>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}

function DoctorWorkspace({ user }) {
  const [stats, setStats] = useState({ total_sessions: 0, total_reports: 0, abnormal_count: 0, waiting_count: 0, health_distribution: [], med_distribution: [] });
  const [queue, setQueue] = useState([]);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [activeConsultation, setActiveConsultation] = useState(null);
  const [decisionSupport, setDecisionSupport] = useState(null);
  const [prescriptionText, setPrescriptionText] = useState('');
  const [prescriptionAlerts, setPrescriptionAlerts] = useState([]);
  const [doctorInput, setDoctorInput] = useState('');
  const [aiPrompt, setAiPrompt] = useState('\u8bf7\u5e2e\u6211\u603b\u7ed3\u5f53\u524d\u75c5\u60c5\uff0c\u5e76\u7ed9\u51fa\u9700\u8981\u7ee7\u7eed\u8ffd\u95ee\u7684\u95ee\u9898\u3002');
  const [reports, setReports] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [selectedDoctorReport, setSelectedDoctorReport] = useState(null);
  const messagesEndRef = useRef(null);

  const openDoctorRecordDetail = async (recordOrId) => {
    const recordId = typeof recordOrId === 'object' ? recordOrId?.id || recordOrId?.record_id : recordOrId;
    if (!recordId) return;
    const needsFetch = typeof recordOrId !== 'object' || !recordOrId.full_report;
    if (!needsFetch) {
      setSelectedDoctorReport(recordOrId);
      return;
    }
    const response = await api.get(`/doctor/medical-records/${recordId}`);
    if (typeof recordOrId === 'object') {
      setSelectedDoctorReport({ ...response.data, similarity_reason: recordOrId.similarity_reason, similarity: recordOrId.similarity, source: recordOrId.source });
      return;
    }
    setSelectedDoctorReport(response.data);
  };

  const fetchQueue = async () => {
    const response = await api.get('/doctor/queue');
    setQueue(response.data);
    if (!activeSessionId && response.data.length > 0) setActiveSessionId(response.data[0].id);
  };

  const fetchDashboard = async () => {
    const [statsResponse, reportsResponse, alertsResponse] = await Promise.all([
      api.get('/admin/stats'),
      api.get('/admin/reports'),
      api.get('/admin/alerts'),
    ]);
    setStats(statsResponse.data);
    setReports(reportsResponse.data);
    setAlerts(alertsResponse.data);
  };

  const fetchConsultationDetail = async (sessionId) => {
    if (!sessionId) return;
    const response = await api.get(`/doctor/consultations/${sessionId}`);
    setActiveConsultation(response.data);
    setDecisionSupport(response.data.decision_support ? {
      ...response.data.decision_support,
      workbench_summary: response.data.workbench_summary,
      soap_preview: response.data.soap_preview,
      soap_markdown: response.data.soap_markdown,
    } : null);
  };

  useEffect(() => {
    fetchQueue().catch((error) => console.error(error));
    fetchDashboard().catch((error) => console.error(error));
  }, []);

  useEffect(() => {
    fetchConsultationDetail(activeSessionId).catch((error) => console.error(error));
  }, [activeSessionId]);

  useEffect(() => {
    const queueTimer = window.setInterval(() => {
      fetchQueue().catch((error) => console.error(error));
      fetchDashboard().catch((error) => console.error(error));
    }, 10000);
    return () => window.clearInterval(queueTimer);
  }, [activeSessionId]);

  useEffect(() => {
    const detailTimer = window.setInterval(() => {
      if (activeSessionId) fetchConsultationDetail(activeSessionId).catch((error) => console.error(error));
    }, 5000);
    return () => window.clearInterval(detailTimer);
  }, [activeSessionId]);

  const healthOption = { tooltip: { trigger: 'item' }, series: [{ type: 'pie', radius: ['38%', '72%'], data: stats.health_distribution }] };
  const medOption = { tooltip: { trigger: 'item' }, series: [{ type: 'pie', roseType: 'area', radius: [28, 92], data: stats.med_distribution }] };
  const workbenchSummary = decisionSupport?.workbench_summary || null;
  const soapPreview = decisionSupport?.soap_preview || null;
  const recordFields = soapPreview?.record_fields || null;
  const topDiseases = decisionSupport?.top_diseases || [];
  const similarCases = decisionSupport?.similar_cases || [];
  const knowledgeHits = decisionSupport?.knowledge_hits || [];

  if (user.role !== 'doctor') return <div className="panel empty-state">{'\u5f53\u524d\u8d26\u53f7\u65e0\u533b\u751f\u5de5\u4f5c\u53f0\u6743\u9650\u3002'}</div>;

  return (
    <div className="stack-layout">
      <div className="stats-grid doctor-stats">
        <div className="panel stat-card"><div className="stat-label">{'\u7d2f\u8ba1\u95ee\u8bca'}</div><div className="stat-value">{stats.total_sessions}</div></div>
        <div className="panel stat-card"><div className="stat-label">{'\u5f85\u63a5\u8bca'}</div><div className="stat-value">{stats.waiting_count}</div></div>
        <div className="panel stat-card"><div className="stat-label">{'\u75c5\u5386\u603b\u6570'}</div><div className="stat-value">{stats.total_reports}</div></div>
        <div className="panel stat-card"><div className="stat-label">{'\u5f02\u5e38\u544a\u8b66'}</div><div className="stat-value">{stats.abnormal_count}</div></div>
      </div>
      <div className="workspace-grid doctor-grid">
        <aside className="panel queue-panel">
          <div className="panel-header compact"><h3>{'\u5019\u8bca\u961f\u5217'}</h3></div>
          <div className="session-list">
            {queue.length === 0 ? <div className="empty-state">{'\u5f53\u524d\u6ca1\u6709\u5f85\u63a5\u8bca\u60a3\u8005\u3002'}</div> : null}
            {queue.map((item) => (
              <button key={item.id} type="button" className={`queue-item ${activeSessionId === item.id ? 'active' : ''}`} onClick={() => setActiveSessionId(item.id)}>
                <div className="queue-head">
                  <span className="queue-name">{item.patient.username}</span>
                  <span className="status-dot" style={{ backgroundColor: item.triage_color }} />
                </div>
                <div className="queue-text">{item.title}</div>
                <div className="queue-meta">
                  <span>{item.triage_label}</span>
                  <span>{statusLabelMap[item.status] || item.status}</span>
                </div>
              </button>
            ))}
          </div>
        </aside>
        <section className="panel consult-panel">
          <div className="panel-header">
            <div>
              <h3>{'\u4e09\u65b9\u540c\u5c4f\u95ee\u8bca'}</h3>
              <p>{'\u60a3\u8005\u3001AI \u548c\u533b\u751f\u7684\u6d88\u606f\u4f1a\u51fa\u73b0\u5728\u540c\u4e00\u6761\u4f1a\u8bdd\u6d41\u4e2d\u3002'}</p>
            </div>
            <div className="inline-actions">
              {activeConsultation && !activeConsultation.doctor?.id ? <button type="button" className="primary-btn" onClick={async () => { await api.post(`/doctor/consultations/${activeConsultation.id}/claim`); await fetchQueue(); await fetchConsultationDetail(activeConsultation.id); }}>{'\u7acb\u5373\u63a5\u8bca'}</button> : null}
              {activeConsultation ? <button type="button" className="secondary-btn" onClick={async () => { await api.post(`/doctor/consultations/${activeSessionId}/complete`); await fetchDashboard(); await fetchQueue(); await fetchConsultationDetail(activeSessionId); alert('\u95ee\u8bca\u5df2\u6807\u8bb0\u5b8c\u6210\u3002'); }}>{'\u7ed3\u675f\u63a5\u8bca'}</button> : null}
              {activeConsultation ? <button type="button" className="ghost-btn" onClick={async () => { const result = await api.get(`/doctor/consultations/${activeSessionId}/decision-support`); setDecisionSupport(result.data); }}>{'\u5237\u65b0\u8f85\u52a9\u5206\u6790'}</button> : null}
              {activeConsultation?.medical_record ? <button type="button" className="ghost-btn" onClick={() => openDoctorRecordDetail(activeConsultation.medical_record)}>{'\u67e5\u770b\u75c5\u5386'}</button> : null}
            </div>
          </div>
          {activeConsultation ? (
            <>
              <div className="consult-topbar">
                <div className="patient-summary">
                  <div className="patient-name">{activeConsultation.patient.username}</div>
                  <div className="muted-text">{`\u4f1a\u8bdd\u53f7\uff1a${activeConsultation.consultation_no}`}</div>
                </div>
                <div className="tag-row">
                  <span className="status-pill neutral">{statusLabelMap[activeConsultation.status] || activeConsultation.status}</span>
                  <span className="status-pill warn">{activeConsultation.triage_label}</span>
                </div>
              </div>
              {workbenchSummary ? (
                <div className="doctor-summary-strip">
                  <div className="doctor-summary-card">
                    <div className="summary-label">{'\u4e3b\u8bc9\u6458\u8981'}</div>
                    <div className="summary-value">{workbenchSummary.chief_complaint}</div>
                  </div>
                  <div className="doctor-summary-card">
                    <div className="summary-label">{'\u75c7\u72b6\u6982\u62ec'}</div>
                    <div className="summary-value">{workbenchSummary.symptom_summary}</div>
                  </div>
                  <div className="doctor-summary-card">
                    <div className="summary-label">{'\u9996\u9009\u79d1\u5ba4'}</div>
                    <div className="summary-value">{workbenchSummary.recommended_department}</div>
                  </div>
                  <div className="doctor-summary-card">
                    <div className="summary-label">{'\u9996\u4f4d\u9274\u522b'}</div>
                    <div className="summary-value">{workbenchSummary.top_diagnosis}</div>
                  </div>
                </div>
              ) : null}
              <MessageList messages={activeConsultation.messages || []} loading={false} chatEndRef={messagesEndRef} compact />
              <CollapsibleSection title={'医生回复'} defaultOpen>
                <div className="doctor-composer">
                  <textarea value={doctorInput} placeholder={'\u8f93\u5165\u533b\u751f\u56de\u590d\uff0c\u4f8b\u5982\uff1a\u8bf7\u8865\u5145\u53d1\u70ed\u6301\u7eed\u65f6\u95f4\u3001\u662f\u5426\u6709\u54b3\u75f0\u3001\u65e2\u5f80\u8fc7\u654f\u53f2\u3002'} onChange={(event) => setDoctorInput(event.target.value)} />
                  <div className="inline-actions">
                    <button type="button" className="primary-btn" onClick={async () => {
                      if (!doctorInput.trim() || !activeSessionId) return;
                      await api.post(`/doctor/consultations/${activeSessionId}/reply`, { text: doctorInput.trim() });
                      setDoctorInput('');
                      await fetchConsultationDetail(activeSessionId);
                      await fetchQueue();
                    }}>{'\u53d1\u9001\u533b\u751f\u56de\u590d'}</button>
                  </div>
                </div>
              </CollapsibleSection>
              <CollapsibleSection title={'AI 辅助建议'} defaultOpen={false}>
                <div className="ai-assist-box">
                  <textarea value={aiPrompt} onChange={(event) => setAiPrompt(event.target.value)} />
                  <div className="inline-actions quick-prompt-row">
                    <button type="button" className="ghost-btn" onClick={() => setAiPrompt('\u8bf7\u603b\u7ed3\u5f53\u524d\u75c5\u60c5\u3001\u5217\u51fa\u5efa\u8bae\u8ffd\u95ee\u4e0e\u98ce\u9669\u63d0\u793a\u3002')}>{'\u75c5\u60c5\u603b\u7ed3'}</button>
                    <button type="button" className="ghost-btn" onClick={() => setAiPrompt('\u8bf7\u7ed9\u51fa\u524d 3 \u4e2a\u521d\u6b65\u9274\u522b\u65b9\u5411\uff0c\u5e76\u8bf4\u660e\u4f9d\u636e\u3002')}>{'\u9274\u522b\u8bca\u65ad'}</button>
                    <button type="button" className="ghost-btn" onClick={() => setAiPrompt('\u8bf7\u6839\u636e\u73b0\u6709\u5bf9\u8bdd\u751f\u6210 SOAP \u7ed3\u6784\u5316\u6458\u8981\u3002')}>{'SOAP \u6458\u8981'}</button>
                  </div>
                  <button type="button" className="secondary-btn" onClick={async () => {
                    if (!aiPrompt.trim() || !activeSessionId) return;
                    await api.post(`/doctor/consultations/${activeSessionId}/ai-message`, { instruction: aiPrompt.trim() });
                    await fetchConsultationDetail(activeSessionId);
                  }}>{'\u8ba9 AI \u53c2\u4e0e\u5206\u6790'}</button>
                </div>
              </CollapsibleSection>
              <CollapsibleSection title={'处方与相互作用检测'} defaultOpen={false}>
                <div className="ai-assist-box">
                  <textarea value={prescriptionText} placeholder={'\u6bcf\u884c\u4e00\u79cd\u836f\uff0c\u683c\u5f0f\uff1a\u836f\u540d,\u526f\u6ce8'} onChange={(event) => setPrescriptionText(event.target.value)} />
                  <div className="inline-actions">
                    <button type="button" className="secondary-btn" onClick={async () => {
                      if (!activeSessionId) return;
                      const items = prescriptionText.split('\n').map((line) => line.trim()).filter(Boolean).map((line) => {
                        const parts = line.split(',');
                        return { drug_name: parts[0]?.trim() || '', notes: parts.slice(1).join(',').trim() };
                      });
                      const result = await api.post(`/doctor/consultations/${activeSessionId}/prescriptions/check`, { items });
                      setPrescriptionAlerts(result.data.alerts || []);
                    }}>{'\u68c0\u67e5\u76f8\u4e92\u4f5c\u7528'}</button>
                    <button type="button" className="primary-btn" onClick={async () => {
                      if (!activeSessionId) return;
                      const items = prescriptionText.split('\n').map((line) => line.trim()).filter(Boolean).map((line) => {
                        const parts = line.split(',');
                        return { drug_name: parts[0]?.trim() || '', notes: parts.slice(1).join(',').trim() };
                      });
                      const result = await api.post(`/doctor/consultations/${activeSessionId}/prescriptions/save`, { items });
                      setPrescriptionAlerts(result.data.alerts || []);
                    }}>{'\u4fdd\u5b58\u5904\u65b9'}</button>
                  </div>
                  {prescriptionAlerts.length ? (
                    <div className="simple-table scroll-box compact-scroll">
                      {prescriptionAlerts.map((item, index) => (
                        <div key={`${item.description}-${index}`} className="table-row disease-row">
                          <div>{(item.pair || []).join(' + ')}</div>
                          <div>{item.severity}</div>
                          <div>{item.description}</div>
                        </div>
                      ))}
                    </div>
                  ) : null}
                </div>
              </CollapsibleSection>
            </>
          ) : <div className="empty-state">{'\u8bf7\u5148\u4ece\u5de6\u4fa7\u5019\u8bca\u961f\u5217\u9009\u62e9\u4e00\u4f4d\u60a3\u8005\u3002'}</div>}
        </section>
        <aside className="panel side-panel">
          <div className="panel-header compact"><h3>{'\u60a3\u8005\u4fe1\u606f'}</h3></div>
          {activeConsultation ? (
            <div className="profile-list">
              <InfoRow label={'\u8d26\u53f7'} value={activeConsultation.patient.username} />
              <InfoRow label={'\u8840\u578b'} value={activeConsultation.patient.blood_type || '\u672a\u77e5'} />
              <InfoRow label={'\u6027\u522b'} value={activeConsultation.patient.gender || '\u672a\u77e5'} />
              <InfoRow label={'\u8fc7\u654f\u53f2'} value={activeConsultation.patient.allergies || '\u6682\u65e0'} />
              <InfoRow label={'\u6162\u75c5\u53f2'} value={activeConsultation.patient.chronic_history || '\u6682\u65e0'} />
              <InfoRow label={'\u804c\u4e1a'} value={activeConsultation.patient.occupation || '\u6682\u65e0'} />
              <InfoRow label={'\u63a5\u8bca\u533b\u751f'} value={activeConsultation.doctor?.username || '\u5c1a\u672a\u63a5\u8bca'} />
              <InfoRow label={'\u5f00\u59cb\u65f6\u95f4'} value={formatDateTime(activeConsultation.started_at)} />
              <InfoRow label={'\u5f53\u524d\u72b6\u6001'} value={statusLabelMap[activeConsultation.status] || activeConsultation.status} />
              {workbenchSummary ? <InfoRow label={'\u98ce\u9669\u7b49\u7ea7'} value={workbenchSummary.triage_label} /> : null}
            </div>
          ) : <div className="empty-state">{'\u6682\u65e0\u4f1a\u8bdd\u8be6\u60c5'}</div>}
        </aside>
      </div>
      <div className="panel">
        <div className="panel-header compact"><h3>{'\u63a5\u8bca\u51b3\u7b56\u5361\u7247'}</h3></div>
        {decisionSupport ? (
          <div className="decision-workbench">
            <div className="decision-hero-card">
              <div className="decision-hero-header">
                <div>
                  <div className="decision-kicker">{'\u5f53\u524d\u63a5\u8bca\u9636\u6bb5'}</div>
                  <div className="decision-hero-title">{workbenchSummary?.top_diagnosis || '\u5f85\u8fdb\u4e00\u6b65\u9274\u522b'}</div>
                </div>
                <div className="tag-row">
                  <span className="status-pill neutral">{activeConsultation?.status ? (statusLabelMap[activeConsultation.status] || activeConsultation.status) : '\u5f85\u63a5\u8bca'}</span>
                  <span className="status-pill warn">{soapPreview?.risk_level || workbenchSummary?.triage_label || '\u4e00\u822c'}</span>
                </div>
              </div>
              <div className="decision-hero-summary">{soapPreview?.clinical_summary || '\u6682\u65e0\u4e34\u5e8a\u6458\u8981'}</div>
              <div className="decision-action-strip">
                <div className="decision-action-card">
                  <div className="summary-label">{'\u5efa\u8bae\u5c31\u8bca\u79d1\u5ba4'}</div>
                  <div className="summary-value">{decisionSupport.department_recommendation?.name || '\u5168\u79d1\u533b\u5b66\u79d1'}</div>
                  <div className="decision-subtext">{decisionSupport.department_recommendation?.reason || '\u7b49\u5f85\u7cfb\u7edf\u751f\u6210\u5bfc\u8bca\u7ed3\u679c'}</div>
                </div>
                <div className="decision-action-card">
                  <div className="summary-label">{'\u75c5\u5386\u843d\u5e93\u72b6\u6001'}</div>
                  <div className="summary-value">{recordFields ? '\u5df2\u5b8c\u6210\u5173\u952e\u5b57\u6bb5\u6620\u5c04' : '\u7b49\u5f85\u751f\u6210 SOAP'}</div>
                  <div className="decision-subtext">{recordFields ? '\u4e3b\u8bc9/\u73b0\u75c5\u53f2/\u65e2\u5f80\u53f2/\u8fc7\u654f\u53f2/\u5904\u7406\u610f\u89c1\u5df2\u53ef\u76f4\u63a5\u7528\u4e8e\u75c5\u5386\u4fdd\u5b58' : '\u5148\u5237\u65b0\u8f85\u52a9\u5206\u6790\u6216\u7ed3\u675f\u63a5\u8bca\u5373\u53ef\u751f\u6210'}</div>
                </div>
              </div>
            </div>
            <div className="decision-grid">
              <DecisionWorkbenchCard title={'\u5bfc\u8bca\u5efa\u8bae'} subtitle={'\u63a8\u8350\u79d1\u5ba4\u4e0e\u5907\u9009\u65b9\u5411'} collapsible defaultOpen>
                {decisionSupport?.department_recommendation ? (
                  <div className="stack-layout scroll-box compact-scroll">
                    <InfoRow label={'\u9996\u9009\u79d1\u5ba4'} value={decisionSupport.department_recommendation.name} />
                    <InfoRow label={'\u63a8\u8350\u4f9d\u636e'} value={decisionSupport.department_recommendation.reason} />
                    {(decisionSupport.department_candidates || []).slice(1).map((item) => (
                      <InfoRow key={item.name} label={'\u5907\u9009\u79d1\u5ba4'} value={`${item.name} | ${item.reason}`} />
                    ))}
                  </div>
                ) : <div className="empty-state">{'\u6682\u65e0\u5bfc\u8bca\u7ed3\u679c'}</div>}
              </DecisionWorkbenchCard>
              <DecisionWorkbenchCard title={'\u9274\u522b\u8bca\u65ad'} subtitle={'Top-5 \u75be\u75c5\u8f85\u52a9\u6392\u5e8f'} collapsible defaultOpen>
                <div className="decision-disease-list scroll-box">
                  {topDiseases.map((item, index) => (
                    <div key={`${item.name}-${index}`} className="decision-disease-item">
                      <div className="decision-disease-head">
                        <strong>{`${index + 1}. ${item.name}`}</strong>
                        <span>{`${Math.round((item.confidence || 0) * 100)}%`}</span>
                      </div>
                      <div className="decision-progress"><span style={{ width: `${Math.round((item.confidence || 0) * 100)}%` }} /></div>
                      <div className="decision-subtext">{`${item.department} | ${item.basis}`}</div>
                    </div>
                  ))}
                  {!topDiseases.length ? <div className="empty-state">{'\u6682\u65e0\u8f85\u52a9\u8bca\u65ad\u7ed3\u679c'}</div> : null}
                </div>
              </DecisionWorkbenchCard>
              <DecisionWorkbenchCard title={'\u76f8\u4f3c\u75c5\u4f8b RAG'} subtitle={'\u5386\u53f2\u5df2\u5b8c\u6210\u75c5\u4f8b\u53ec\u56de\u53c2\u8003'} collapsible defaultOpen={false}>
                <div className="similar-case-list scroll-box">
                  {similarCases.map((item) => (
                    <div key={`case-${item.record_id}`} className="similar-case-card">
                      <div className="similar-case-head">
                        <strong>{item.chief_complaint || `病历 #${item.record_id}`}</strong>
                        <span>{`${Math.round((item.similarity || 0) * 100)}%`}</span>
                      </div>
                      <div className="similar-case-meta">
                        <span>{item.department || '未分科'}</span>
                        <span>{item.triage_label || '一般'}</span>
                        <span>{item.source === 'vector' ? '向量检索' : '规则兜底'}</span>
                      </div>
                      <div className="tag-row">
                        {(item.similarity_reason?.ranking_tags || []).map((tag) => (
                          <span key={`${item.record_id}-${tag}`} className="soft-tag">{tag}</span>
                        ))}
                      </div>
                      <div className="similar-case-reason">{item.similarity_reason?.summary || '系统基于症状、分诊等级与诊断方向综合判断相似度。'}</div>
                      <div className="decision-subtext">{item.diagnosis_result || '暂无诊断意见'}</div>
                      <div className="similar-case-plan">{item.treatment_plan || '暂无处理意见'}</div>
                      <div className="inline-actions">
                        <button type="button" className="ghost-btn" onClick={() => openDoctorRecordDetail(item)}>{'查看完整病历'}</button>
                      </div>
                    </div>
                  ))}
                  {!similarCases.length ? <div className="empty-state">{'\u5f53\u524d\u6682\u65e0\u53ef\u53c2\u8003\u7684\u5386\u53f2\u76f8\u4f3c\u75c5\u4f8b'}</div> : null}
                </div>
              </DecisionWorkbenchCard>
              <DecisionWorkbenchCard title={'知识库 RAG'} subtitle={'命中的医学知识片段预览'} collapsible defaultOpen={false}>
                <div className="similar-case-list scroll-box">
                  {knowledgeHits.map((item, index) => (
                    <div key={`knowledge-${index}`} className="knowledge-hit-card">
                      <div className="similar-case-head">
                        <strong>{item.title || `知识片段 ${index + 1}`}</strong>
                        <span>{item.tag || '知识命中'}</span>
                      </div>
                      <div className="knowledge-hit-preview">{item.preview || '暂无预览内容'}</div>
                    </div>
                  ))}
                  {!knowledgeHits.length ? <div className="empty-state">{'当前暂无命中的知识片段'}</div> : null}
                </div>
              </DecisionWorkbenchCard>
              <DecisionWorkbenchCard title={'\u75c5\u5386\u5173\u952e\u6620\u5c04'} subtitle={'SOAP \u751f\u6210\u540e\u53ef\u76f4\u63a5\u843d\u5e93'} collapsible defaultOpen={false}>
                {recordFields ? (
                  <div className="record-field-grid scroll-box">
                    <RecordFieldCard label={'\u4e3b\u8bc9'} value={recordFields.chief_complaint} />
                    <RecordFieldCard label={'\u73b0\u75c5\u53f2'} value={recordFields.present_illness} />
                    <RecordFieldCard label={'\u65e2\u5f80\u53f2'} value={recordFields.past_history} />
                    <RecordFieldCard label={'\u8fc7\u654f\u53f2'} value={recordFields.allergy_history} />
                    <RecordFieldCard label={'\u8bca\u65ad\u610f\u89c1'} value={recordFields.diagnosis_opinion} />
                    <RecordFieldCard label={'\u5904\u7406\u610f\u89c1'} value={recordFields.handling_opinion} />
                  </div>
                ) : <div className="empty-state">{'\u6682\u672a\u751f\u6210\u7ed3\u6784\u5316\u75c5\u5386\u5b57\u6bb5'}</div>}
              </DecisionWorkbenchCard>
            </div>
          </div>
        ) : <div className="empty-state">{'\u6682\u65e0\u8f85\u52a9\u5206\u6790\u7ed3\u679c'}</div>}
      </div>
      <div className="panel">
        <div className="panel-header compact"><h3>{'SOAP \u7ed3\u6784\u5316\u9884\u89c8'}</h3></div>
        {soapPreview ? (
          <div className="stack-layout">
            <div className="soap-meta-strip">
              <div className="doctor-summary-card">
                <div className="summary-label">{'\u4e3b\u8bc9\u6458\u8981'}</div>
                <div className="summary-value">{soapPreview.chief_complaint || '\u6682\u65e0'}</div>
              </div>
              <div className="doctor-summary-card">
                <div className="summary-label">{'\u4e34\u5e8a\u6458\u8981'}</div>
                <div className="summary-value">{soapPreview.clinical_summary || '\u6682\u65e0'}</div>
              </div>
              <div className="doctor-summary-card">
                <div className="summary-label">{'\u98ce\u9669\u7b49\u7ea7'}</div>
                <div className="summary-value">{soapPreview.risk_level || '\u4e00\u822c'}</div>
              </div>
              <div className="doctor-summary-card">
                <div className="summary-label">{'\u9996\u4f4d\u9274\u522b'}</div>
                <div className="summary-value">{soapPreview.top_diagnosis || '\u5f85\u8fdb\u4e00\u6b65\u9274\u522b'}</div>
              </div>
            </div>
            {recordFields ? (
              <div className="record-field-grid">
                <RecordFieldCard label={'\u4e3b\u8bc9'} value={recordFields.chief_complaint} />
                <RecordFieldCard label={'\u73b0\u75c5\u53f2'} value={recordFields.present_illness} />
                <RecordFieldCard label={'\u65e2\u5f80\u53f2'} value={recordFields.past_history} />
                <RecordFieldCard label={'\u8fc7\u654f\u53f2'} value={recordFields.allergy_history} />
                <RecordFieldCard label={'\u8bca\u65ad\u610f\u89c1'} value={recordFields.diagnosis_opinion} />
                <RecordFieldCard label={'\u5904\u7406\u610f\u89c1'} value={recordFields.handling_opinion} />
              </div>
            ) : null}
            <div className="soap-grid">
              <SoapSection title="S" items={soapPreview.subjective} collapsible />
              <SoapSection title="O" items={soapPreview.objective} collapsible />
              <SoapSection title="A" items={soapPreview.assessment} collapsible />
              <SoapSection title="P" items={soapPreview.plan} collapsible />
            </div>
            {decisionSupport.soap_markdown ? (
              <div className="soap-markdown-panel scroll-box">
                <div className="ai-assist-title">{'SOAP \u75c5\u5386 Markdown \u9884\u89c8'}</div>
                <MessageMarkdown content={decisionSupport.soap_markdown} />
              </div>
            ) : null}
          </div>
        ) : <div className="empty-state">{'\u6682\u65e0 SOAP \u9884\u89c8'}</div>}
      </div>
      <div className="workspace-grid analytics-grid">
        <div className="panel">
          <div className="panel-header compact"><h3>{'\u5065\u5eb7\u72b6\u6001\u5206\u5e03'}</h3></div>
          <ReactECharts option={healthOption} style={{ height: 280 }} />
        </div>
        <div className="panel">
          <div className="panel-header compact"><h3>{'\u836f\u54c1\u5206\u7c7b\u5206\u5e03'}</h3></div>
          <ReactECharts option={medOption} style={{ height: 280 }} />
        </div>
      </div>
      <div className="workspace-grid two-col">
        <div className="panel">
          <div className="panel-header compact"><h3>{'\u6700\u8fd1\u75c5\u5386'}</h3></div>
          <div className="report-list">
            {reports.slice(0, 6).map((report) => (
              <button key={report.id} type="button" className="report-item" onClick={() => setSelectedDoctorReport(report)}>
                <div>
                  <div className="report-title">{`病历 #${report.id}`}</div>
                  <div className="muted-text">{`${report.patient_name || report.username || '未知患者'} · ${formatDateTime(report.created_at)}`}</div>
                </div>
                <span>{'查看详情'}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="panel">
          <div className="panel-header compact"><h3>{'\u5f02\u5e38\u5065\u5eb7\u544a\u8b66'}</h3></div>
          <div className="simple-table">
            {alerts.slice(0, 6).map((alert) => (
              <div key={alert.id} className="table-row"><div>{alert.username}</div><div>{alert.metric_name}</div><div>{alert.value} {alert.unit}</div><div>{alert.status}</div></div>
            ))}
          </div>
        </div>
      </div>
      {selectedDoctorReport ? (
        <Modal title={`病历详情 #${selectedDoctorReport.id}`} onClose={() => setSelectedDoctorReport(null)}>
          <div className="stack-layout">
            <div className="panel record-preview-panel">
              <div className="panel-header compact">
                <div>
                  <h3>{'结构化病历摘要'}</h3>
                  <p>{`${selectedDoctorReport.patient_name || '未知患者'} | ${selectedDoctorReport.doctor_name || '未分配医生'} | ${formatDateTime(selectedDoctorReport.created_at)}`}</p>
                </div>
                <div className="inline-actions">
                  <button type="button" className="secondary-btn" onClick={() => printMedicalRecord(selectedDoctorReport)}>{'打印病历'}</button>
                </div>
              </div>
              <div className="record-field-grid">
                <RecordFieldCard label={'主诉'} value={selectedDoctorReport.record_fields?.chief_complaint || selectedDoctorReport.chief_complaint} />
                <RecordFieldCard label={'现病史'} value={selectedDoctorReport.record_fields?.present_illness || selectedDoctorReport.present_illness} />
                <RecordFieldCard label={'既往史'} value={selectedDoctorReport.record_fields?.past_history || selectedDoctorReport.past_history} />
                <RecordFieldCard label={'过敏史'} value={selectedDoctorReport.record_fields?.allergy_history} />
                <RecordFieldCard label={'诊断意见'} value={selectedDoctorReport.record_fields?.diagnosis_opinion || selectedDoctorReport.diagnosis_result} />
                <RecordFieldCard label={'处理意见'} value={selectedDoctorReport.record_fields?.handling_opinion || selectedDoctorReport.treatment_plan} />
              </div>
            </div>
            <div className="panel record-preview-panel">
              <div className="panel-header compact"><h3>{'病历 Markdown 预览'}</h3></div>
              {selectedDoctorReport.similarity_reason ? (
                <>
                  <div className="panel-header compact"><h3>{'相似原因说明'}</h3></div>
                  <div className="record-field-grid">
                    <RecordFieldCard label={'共同症状关键词'} value={(selectedDoctorReport.similarity_reason.common_keywords || []).join('、') || '暂无明显重合'} />
                    <RecordFieldCard
                      label={'相近分诊等级'}
                      value={
                        selectedDoctorReport.similarity_reason.same_triage
                          ? `${selectedDoctorReport.similarity_reason.current_triage}（与当前病例一致）`
                          : `${selectedDoctorReport.similarity_reason.current_triage} / ${selectedDoctorReport.similarity_reason.history_triage}`
                      }
                    />
                    <RecordFieldCard label={'相近诊断方向'} value={selectedDoctorReport.similarity_reason.history_direction || '常见门诊疾病方向'} />
                  </div>
                  <div className="similar-case-reason detail">{selectedDoctorReport.similarity_reason.summary}</div>
                  <div className="panel-header compact"><h3>{'病历 Markdown 预览'}</h3></div>
                </>
              ) : null}
              <MessageMarkdown content={selectedDoctorReport.full_report} />
            </div>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}

function ProfileView({ user }) {
  const [profile, setProfile] = useState(null);
  const [patientForm, setPatientForm] = useState({ gender: 'unknown', birthday: '', blood_type: 'unknown', allergies: '', chronic_history: '', occupation: '' });
  const [doctorForm, setDoctorForm] = useState({ title: '', department_id: '', expertise: '', profile: '', license_no: '' });

  const fetchProfile = async () => {
    const response = await api.get('/profile/me');
    setProfile(response.data);
    if (response.data.patient_profile) setPatientForm(response.data.patient_profile);
    if (response.data.doctor_profile) setDoctorForm({ ...response.data.doctor_profile, department_id: response.data.doctor_profile.department_id || '' });
  };

  useEffect(() => {
    fetchProfile().catch((error) => console.error(error));
  }, []);

  if (!profile) return <div className="panel empty-state">{'\u6b63\u5728\u52a0\u8f7d\u6863\u6848...'}</div>;

  return (
    <div className="workspace-grid analytics-grid">
      {profile.patient_profile ? (
        <div className="panel">
          <div className="panel-header compact"><h3>{'\u60a3\u8005\u6863\u6848'}</h3></div>
          <div className="modal-form">
            <select value={patientForm.gender} onChange={(event) => setPatientForm({ ...patientForm, gender: event.target.value })}>
              <option value="unknown">{'\u672a\u77e5'}</option>
              <option value="male">{'\u7537'}</option>
              <option value="female">{'\u5973'}</option>
              <option value="other">{'\u5176\u4ed6'}</option>
            </select>
            <input type="date" value={patientForm.birthday || ''} onChange={(event) => setPatientForm({ ...patientForm, birthday: event.target.value })} />
            <select value={patientForm.blood_type} onChange={(event) => setPatientForm({ ...patientForm, blood_type: event.target.value })}>
              <option value="unknown">{'\u672a\u77e5\u8840\u578b'}</option>
              <option value="A">A</option>
              <option value="B">B</option>
              <option value="AB">AB</option>
              <option value="O">O</option>
            </select>
            <textarea placeholder={'\u8fc7\u654f\u53f2'} value={patientForm.allergies || ''} onChange={(event) => setPatientForm({ ...patientForm, allergies: event.target.value })} />
            <textarea placeholder={'\u6162\u75c5\u53f2'} value={patientForm.chronic_history || ''} onChange={(event) => setPatientForm({ ...patientForm, chronic_history: event.target.value })} />
            <input placeholder={'\u804c\u4e1a'} value={patientForm.occupation || ''} onChange={(event) => setPatientForm({ ...patientForm, occupation: event.target.value })} />
            <button type="button" className="primary-btn" onClick={async () => { await api.put('/profile/patient', patientForm); alert('\u60a3\u8005\u6863\u6848\u5df2\u66f4\u65b0'); await fetchProfile(); }}>{'\u4fdd\u5b58\u6863\u6848'}</button>
          </div>
        </div>
      ) : null}
      {profile.doctor_profile ? (
        <div className="panel">
          <div className="panel-header compact"><h3>{'\u533b\u751f\u6267\u4e1a\u4fe1\u606f'}</h3></div>
          <div className="modal-form">
            <input placeholder={'\u804c\u79f0'} value={doctorForm.title || ''} onChange={(event) => setDoctorForm({ ...doctorForm, title: event.target.value })} />
            <select value={doctorForm.department_id || ''} onChange={(event) => setDoctorForm({ ...doctorForm, department_id: Number(event.target.value) || null })}>
              <option value="">{'\u9009\u62e9\u79d1\u5ba4'}</option>
              {(profile.departments || []).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
            <textarea placeholder={'\u64c5\u957f\u9886\u57df'} value={doctorForm.expertise || ''} onChange={(event) => setDoctorForm({ ...doctorForm, expertise: event.target.value })} />
            <textarea placeholder={'\u7b80\u4ecb'} value={doctorForm.profile || ''} onChange={(event) => setDoctorForm({ ...doctorForm, profile: event.target.value })} />
            <input placeholder={'\u6267\u4e1a\u8bc1\u53f7'} value={doctorForm.license_no || ''} onChange={(event) => setDoctorForm({ ...doctorForm, license_no: event.target.value })} />
            <button type="button" className="primary-btn" onClick={async () => { await api.put('/profile/doctor', doctorForm); alert('\u533b\u751f\u8d44\u6599\u5df2\u66f4\u65b0'); await fetchProfile(); }}>{'\u4fdd\u5b58\u4fe1\u606f'}</button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function AdminDataCenter({ user }) {
  const [tables, setTables] = useState([]);
  const [selectedTable, setSelectedTable] = useState('');
  const [tableDetail, setTableDetail] = useState(null);
  const [rows, setRows] = useState([]);
  const [formState, setFormState] = useState({});
  const [editingId, setEditingId] = useState(null);
  const [keyword, setKeyword] = useState('');
  const [detailRecord, setDetailRecord] = useState(null);

  const buildEmptyForm = (columns) => {
    const nextForm = {};
    (columns || []).forEach((column) => {
      if (!column.editable) return;
      nextForm[column.name] = column.kind === 'json' ? '{}' : '';
    });
    return nextForm;
  };

  const formatFormValue = (column, value) => {
    if (value === null || value === undefined) return column.kind === 'json' ? '{}' : '';
    if (column.kind === 'json') return JSON.stringify(value, null, 2);
    if (column.kind === 'datetime') return String(value).slice(0, 16);
    if (column.kind === 'date') return String(value).slice(0, 10);
    return String(value);
  };

  const formatCellValue = (value) => {
    if (value === null || value === undefined || value === '') return '暂无';
    if (typeof value === 'object') return JSON.stringify(value);
    return String(value);
  };

  const getColumnOptionLabel = (column, value) => {
    if (!column?.options?.length) return null;
    const match = column.options.find((option) => String(option.value) === String(value));
    return match?.label || null;
  };

  const renderCellValue = (column, row) => {
    const value = row[column.name];
    const optionLabel = getColumnOptionLabel(column, value);
    return optionLabel || formatCellValue(value);
  };

  const loadMeta = async () => {
    const response = await api.get('/admin/data-meta');
    setTables(response.data.tables || []);
    if (!selectedTable && response.data.tables?.length) setSelectedTable(response.data.tables[0].key);
  };

  const loadTable = async (tableKey) => {
    if (!tableKey) return;
    const response = await api.get(`/admin/data/${tableKey}`);
    setTableDetail(response.data.table);
    setRows(response.data.rows || []);
    setFormState(buildEmptyForm(response.data.table?.columns));
    setEditingId(null);
  };

  useEffect(() => {
    if (user.role !== 'admin') return;
    loadMeta().catch((error) => console.error(error));
  }, [user.role]);

  useEffect(() => {
    loadTable(selectedTable).catch((error) => console.error(error));
  }, [selectedTable]);

  const startEdit = (row) => {
    setEditingId(row.id);
    setDetailRecord(null);
    const nextForm = {};
    (tableDetail?.columns || []).forEach((column) => {
      if (!column.editable) return;
      nextForm[column.name] = formatFormValue(column, row[column.name]);
    });
    setFormState(nextForm);
  };

  const resetForm = () => {
    setEditingId(null);
    setDetailRecord(null);
    setFormState(buildEmptyForm(tableDetail?.columns));
  };

  const handleSubmit = async () => {
    const payload = {};
    (tableDetail?.columns || []).forEach((column) => {
      if (!column.editable) return;
      payload[column.name] = formState[column.name];
    });
    if (editingId) await api.put(`/admin/data/${selectedTable}/${editingId}`, payload);
    else await api.post(`/admin/data/${selectedTable}`, payload);
    await loadTable(selectedTable);
  };

  const filteredRows = rows.filter((row) => {
    if (!keyword.trim()) return true;
    const text = Object.values(row).map((value) => formatCellValue(value)).join(' ').toLowerCase();
    return text.includes(keyword.trim().toLowerCase());
  });

  const openDetail = async (row) => {
    const response = await api.get(`/admin/data/${selectedTable}/${row.id}`);
    setDetailRecord(response.data);
  };

  if (user.role !== 'admin') return <div className="panel empty-state">{'当前账号无后台数据中心权限'}</div>;

  return (
    <div className="admin-data-shell">
      <aside className="panel admin-table-sidebar">
        <div className="panel-header compact"><h3>{'数据表导航'}</h3></div>
        <div className="nav-group">
          {tables.map((table) => (
            <button key={table.key} type="button" className={`nav-item ${selectedTable === table.key ? 'active' : ''}`} onClick={() => setSelectedTable(table.key)}>
              {table.label}
            </button>
          ))}
        </div>
      </aside>
      <div className="stack-layout">
        <div className="panel">
          <div className="panel-header">
            <div>
              <h3>{tableDetail?.label || '后台数据管理'}</h3>
              <p>{tableDetail?.description || '支持按表查看、增删改查系统数据库信息，适合答辩演示后台管理能力。'}</p>
            </div>
            <div className="toolbar-row">
              <input placeholder={'搜索当前表数据'} value={keyword} onChange={(event) => setKeyword(event.target.value)} />
              <button type="button" className="ghost-btn" onClick={resetForm}>{editingId ? '取消编辑' : '清空表单'}</button>
            </div>
          </div>
          <div className="stats-grid admin-stats-grid">
            <div className="panel stat-card"><div className="stat-label">{'当前表数据量'}</div><div className="stat-value">{tableDetail?.row_count ?? 0}</div></div>
            <div className="panel stat-card"><div className="stat-label">{'可编辑字段'}</div><div className="stat-value">{tableDetail?.editable_count ?? 0}</div></div>
            <div className="panel stat-card"><div className="stat-label">{'关联字段'}</div><div className="stat-value">{tableDetail?.relation_count ?? 0}</div></div>
          </div>
          <div className="admin-form-grid">
            {(tableDetail?.columns || []).filter((column) => column.editable).map((column) => (
              <label key={column.name} className={`admin-field ${column.kind === 'textarea' || column.kind === 'json' ? 'wide' : ''}`}>
                <span>{column.label}</span>
                {column.options?.length ? (
                  <select value={formState[column.name] ?? ''} onChange={(event) => setFormState({ ...formState, [column.name]: event.target.value })}>
                    <option value="">{column.nullable ? '留空' : '请选择'}</option>
                    {column.options.map((option) => <option key={`${column.name}-${option.value}`} value={option.value}>{option.label}</option>)}
                  </select>
                ) : column.enum_values?.length ? (
                  <select value={formState[column.name] ?? ''} onChange={(event) => setFormState({ ...formState, [column.name]: event.target.value })}>
                    <option value="">{column.nullable ? '留空' : '请选择'}</option>
                    {column.enum_values.map((value) => <option key={`${column.name}-${value}`} value={value}>{value}</option>)}
                  </select>
                ) : column.kind === 'textarea' || column.kind === 'json' ? (
                  <textarea rows={4} value={formState[column.name] ?? ''} onChange={(event) => setFormState({ ...formState, [column.name]: event.target.value })} />
                ) : (
                  <input
                    type={column.kind === 'integer' || column.kind === 'number' ? 'number' : column.kind === 'date' ? 'date' : column.kind === 'datetime' ? 'datetime-local' : 'text'}
                    value={formState[column.name] ?? ''}
                    onChange={(event) => setFormState({ ...formState, [column.name]: event.target.value })}
                  />
                )}
              </label>
            ))}
          </div>
          <div className="inline-actions">
            <button type="button" className="primary-btn" onClick={handleSubmit}>{editingId ? '保存修改' : '新增记录'}</button>
            <button type="button" className="secondary-btn" onClick={() => loadTable(selectedTable)}>{'刷新当前表'}</button>
          </div>
        </div>
        <div className="panel">
          <div className="panel-header compact"><h3>{'数据列表'}</h3></div>
          <div className="admin-table-wrap">
            <table className="admin-data-table">
              <thead>
                <tr>
                  {(tableDetail?.columns || []).map((column) => <th key={column.name}>{column.label}</th>)}
                  <th>{'操作'}</th>
                </tr>
              </thead>
              <tbody>
                {filteredRows.map((row) => (
                  <tr key={`${selectedTable}-${row.id}`}>
                    {(tableDetail?.columns || []).map((column) => <td key={`${row.id}-${column.name}`}>{renderCellValue(column, row)}</td>)}
                    <td>
                      <div className="inline-actions">
                        {['consultations', 'medical_records', 'chat_logs'].includes(selectedTable) ? (
                          <button type="button" className="secondary-btn" onClick={() => openDetail(row)}>{'详情'}</button>
                        ) : null}
                        <button type="button" className="ghost-btn" onClick={() => startEdit(row)}>{'编辑'}</button>
                        <button type="button" className="danger-btn" onClick={async () => {
                          const summaryColumn = (tableDetail?.columns || []).find((column) => !column.primary_key) || tableDetail?.columns?.[0];
                          const summary = summaryColumn ? renderCellValue(summaryColumn, row) : `#${row.id}`;
                          if (!window.confirm(`确认删除“${summary}”吗？\n此操作会直接影响 ${tableDetail?.label || '当前数据表'}。`)) return;
                          await api.delete(`/admin/data/${selectedTable}/${row.id}`);
                          await loadTable(selectedTable);
                        }}>{'删除'}</button>
                      </div>
                    </td>
                  </tr>
                ))}
                {!filteredRows.length ? (
                  <tr>
                    <td colSpan={(tableDetail?.columns?.length || 0) + 1} className="empty-state">{'当前表暂无数据'}</td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </div>
      </div>
      {detailRecord ? (
        <Modal title={`${detailRecord.table.label}详情`} onClose={() => setDetailRecord(null)}>
          <div className="stack-layout">
            <div className="panel record-preview-panel">
              <div className="panel-header compact">
                <div>
                  <h3>{detailRecord.detail?.title || '详情'}</h3>
                  <p>{detailRecord.table.description}</p>
                </div>
              </div>
              <div className="record-field-grid">
                {(detailRecord.detail?.blocks || []).map((block) => (
                  <RecordFieldCard key={`${block.label}-${block.value}`} label={block.label} value={block.value} />
                ))}
              </div>
            </div>
            <div className="panel record-preview-panel">
              <div className="panel-header compact"><h3>{'原始字段数据'}</h3></div>
              <div className="admin-detail-grid">
                {(detailRecord.table.columns || []).map((column) => (
                  <RecordFieldCard key={`raw-${column.name}`} label={column.label} value={renderCellValue(column, detailRecord.row)} />
                ))}
              </div>
            </div>
            {detailRecord.detail?.markdown ? (
              <div className="panel record-preview-panel">
                <div className="panel-header compact"><h3>{'结构化内容预览'}</h3></div>
                <MessageMarkdown content={detailRecord.detail.markdown} />
              </div>
            ) : null}
          </div>
        </Modal>
      ) : null}
    </div>
  );
}

function AdminConfigView({ user }) {
  const [diseases, setDiseases] = useState([]);
  const [prompts, setPrompts] = useState([]);
  const [runtimeConfig, setRuntimeConfig] = useState({ default_scene: 'general', temperature: 0.3, top_p: 0.8, prompt_prefix: '' });
  const [diseaseForm, setDiseaseForm] = useState({ icd_code: '', name: '', symptoms: '', treatment_plan: '' });
  const [promptForm, setPromptForm] = useState({ scene: 'general', version: 'v1', template_content: '', temperature: 0.3, top_p: 0.8, is_active: 1 });
  const [editingDiseaseId, setEditingDiseaseId] = useState(null);
  const [editingPromptId, setEditingPromptId] = useState(null);

  const refreshAll = async () => {
    const [diseaseRes, promptRes, runtimeRes] = await Promise.all([
      api.get('/admin/diseases'),
      api.get('/admin/prompts'),
      api.get('/admin/runtime-config'),
    ]);
    setDiseases(diseaseRes.data);
    setPrompts(promptRes.data);
    setRuntimeConfig(runtimeRes.data);
  };

  useEffect(() => {
    if (user.role !== 'admin') return;
    refreshAll().catch((error) => console.error(error));
  }, [user.role]);

  if (user.role !== 'admin') return <div className="panel empty-state">{'\u5f53\u524d\u8d26\u53f7\u65e0\u6743\u9650'}</div>;

  return (
    <div className="stack-layout">
      <div className="workspace-grid analytics-grid">
        <div className="panel">
          <div className="panel-header compact"><h3>{'\u533b\u7597\u77e5\u8bc6\u5e93\u7ba1\u7406'}</h3></div>
          <div className="modal-form">
            <input placeholder="ICD" value={diseaseForm.icd_code} onChange={(event) => setDiseaseForm({ ...diseaseForm, icd_code: event.target.value })} />
            <input placeholder={'\u75be\u75c5\u540d\u79f0'} value={diseaseForm.name} onChange={(event) => setDiseaseForm({ ...diseaseForm, name: event.target.value })} />
            <textarea placeholder={'\u5178\u578b\u75c7\u72b6'} value={diseaseForm.symptoms} onChange={(event) => setDiseaseForm({ ...diseaseForm, symptoms: event.target.value })} />
            <textarea placeholder={'\u6cbb\u7597\u65b9\u6848'} value={diseaseForm.treatment_plan} onChange={(event) => setDiseaseForm({ ...diseaseForm, treatment_plan: event.target.value })} />
            <div className="inline-actions">
              <button type="button" className="primary-btn" onClick={async () => {
                if (!diseaseForm.name?.trim()) {
                  alert('\u8bf7\u5148\u586b\u5199\u75be\u75c5\u540d\u79f0');
                  return;
                }
                if (editingDiseaseId) {
                  await api.put(`/admin/diseases/${editingDiseaseId}`, diseaseForm);
                } else {
                  await api.post('/admin/diseases', diseaseForm);
                }
                setDiseaseForm({ icd_code: '', name: '', symptoms: '', treatment_plan: '' });
                setEditingDiseaseId(null);
                await refreshAll();
              }}>{editingDiseaseId ? '\u4fdd\u5b58\u4fee\u6539' : '\u65b0\u589e\u75be\u75c5'}</button>
              {editingDiseaseId ? (
                <button type="button" className="ghost-btn" onClick={() => {
                  setEditingDiseaseId(null);
                  setDiseaseForm({ icd_code: '', name: '', symptoms: '', treatment_plan: '' });
                }}>{'\u53d6\u6d88\u7f16\u8f91'}</button>
              ) : null}
            </div>
          </div>
          <div className="simple-table">
            {diseases.slice(0, 12).map((item) => (
              <div key={item.id} className="table-row disease-row">
                <div>{item.name}</div>
                <div>{item.icd_code}</div>
                <div>{item.symptoms}</div>
                <div>{item.treatment_plan}</div>
                <div className="inline-actions">
                  <button type="button" className="ghost-btn" onClick={() => {
                    setEditingDiseaseId(item.id);
                    setDiseaseForm({
                      icd_code: item.icd_code || '',
                      name: item.name || '',
                      symptoms: item.symptoms || '',
                      treatment_plan: item.treatment_plan || '',
                    });
                  }}>{'\u7f16\u8f91'}</button>
                  <button type="button" className="ghost-btn" onClick={async () => {
                    if (!window.confirm('\u786e\u8ba4\u5220\u9664\u8be5\u75be\u75c5\u77e5\u8bc6\u5417\uff1f')) return;
                    await api.delete(`/admin/diseases/${item.id}`);
                    await refreshAll();
                  }}>{'\u5220\u9664'}</button>
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="panel">
          <div className="panel-header compact"><h3>{'Prompt / \u6a21\u578b\u53c2\u6570'}</h3></div>
          <div className="modal-form">
            <input placeholder={'\u573a\u666f'} value={promptForm.scene} onChange={(event) => setPromptForm({ ...promptForm, scene: event.target.value })} />
            <input placeholder={'\u7248\u672c'} value={promptForm.version} onChange={(event) => setPromptForm({ ...promptForm, version: event.target.value })} />
            <textarea placeholder={'Prompt \u5185\u5bb9'} value={promptForm.template_content} onChange={(event) => setPromptForm({ ...promptForm, template_content: event.target.value })} />
            <input type="number" step="0.1" value={promptForm.temperature} onChange={(event) => setPromptForm({ ...promptForm, temperature: Number(event.target.value) })} />
            <input type="number" step="0.1" value={promptForm.top_p} onChange={(event) => setPromptForm({ ...promptForm, top_p: Number(event.target.value) })} />
            <div className="inline-actions">
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={Boolean(promptForm.is_active)}
                  onChange={(event) => setPromptForm({ ...promptForm, is_active: event.target.checked ? 1 : 0 })}
                />
                {'\u8bbe\u4e3a\u5f53\u524d\u573a\u666f\u751f\u6548\u7248\u672c'}
              </label>
              <button type="button" className="primary-btn" onClick={async () => {
                if (!promptForm.scene?.trim() || !promptForm.version?.trim() || !promptForm.template_content?.trim()) {
                  alert('\u8bf7\u5b8c\u6574\u586b\u5199 Prompt \u4fe1\u606f');
                  return;
                }
                if (editingPromptId) {
                  await api.put(`/admin/prompts/${editingPromptId}`, promptForm);
                } else {
                  await api.post('/admin/prompts', promptForm);
                }
                setEditingPromptId(null);
                setPromptForm({ scene: 'general', version: 'v1', template_content: '', temperature: 0.3, top_p: 0.8, is_active: 1 });
                await refreshAll();
              }}>{editingPromptId ? '\u4fdd\u5b58 Prompt' : '\u65b0\u589e Prompt'}</button>
              {editingPromptId ? (
                <button type="button" className="ghost-btn" onClick={() => {
                  setEditingPromptId(null);
                  setPromptForm({ scene: 'general', version: 'v1', template_content: '', temperature: 0.3, top_p: 0.8, is_active: 1 });
                }}>{'\u53d6\u6d88\u7f16\u8f91'}</button>
              ) : null}
            </div>
          </div>
          <div className="simple-table">
            {prompts.slice(0, 12).map((item) => (
              <div key={item.id} className="table-row disease-row">
                <div>{item.scene}</div>
                <div>{item.version}</div>
                <div>{item.temperature}</div>
                <div>{item.top_p}</div>
                <div>{item.is_active ? '\u751f\u6548\u4e2d' : '\u672a\u751f\u6548'}</div>
                <div className="inline-actions">
                  <button type="button" className="ghost-btn" onClick={() => {
                    setEditingPromptId(item.id);
                    setPromptForm({
                      scene: item.scene || 'general',
                      version: item.version || 'v1',
                      template_content: item.template_content || '',
                      temperature: Number(item.temperature ?? 0.3),
                      top_p: Number(item.top_p ?? 0.8),
                      is_active: Number(item.is_active ?? 1),
                    });
                  }}>{'\u7f16\u8f91'}</button>
                  <button type="button" className="ghost-btn" onClick={async () => {
                    if (!window.confirm('\u786e\u8ba4\u5220\u9664\u8be5 Prompt \u6a21\u677f\u5417\uff1f')) return;
                    await api.delete(`/admin/prompts/${item.id}`);
                    await refreshAll();
                  }}>{'\u5220\u9664'}</button>
                </div>
              </div>
            ))}
          </div>
          <div className="modal-form">
            <input placeholder={'\u9ed8\u8ba4\u573a\u666f'} value={runtimeConfig.default_scene || ''} onChange={(event) => setRuntimeConfig({ ...runtimeConfig, default_scene: event.target.value })} />
            <input type="number" step="0.1" value={runtimeConfig.temperature} onChange={(event) => setRuntimeConfig({ ...runtimeConfig, temperature: Number(event.target.value) })} />
            <input type="number" step="0.1" value={runtimeConfig.top_p} onChange={(event) => setRuntimeConfig({ ...runtimeConfig, top_p: Number(event.target.value) })} />
            <textarea placeholder={'\u5168\u5c40 Prompt \u524d\u7f00'} value={runtimeConfig.prompt_prefix || ''} onChange={(event) => setRuntimeConfig({ ...runtimeConfig, prompt_prefix: event.target.value })} />
            <button type="button" className="secondary-btn" onClick={async () => { await api.put('/admin/runtime-config', runtimeConfig); alert('\u8fd0\u884c\u53c2\u6570\u5df2\u66f4\u65b0'); }}>{'\u4fdd\u5b58\u8fd0\u884c\u53c2\u6570'}</button>
          </div>
        </div>
      </div>
    </div>
  );
}

function MessageList({ messages, loading, chatEndRef, compact = false }) {
  return (
    <div className={`message-list ${compact ? 'compact-scroll' : ''}`}>
      {messages.map((message) => (
        <div key={message.id} className={`message-row ${message.role}`}>
          <div className="message-avatar">{message.role === 'patient' ? '\u60a3' : message.role === 'doctor' ? '\u533b' : message.role === 'ai' ? 'AI' : '\u7cfb'}</div>
          <div className="message-card">
            <div className="message-head">
              <span>{message.sender_name}</span>
              <span>{formatDateTime(message.created_at)}</span>
            </div>
            {message.role === 'patient' ? <div className="message-plain">{message.content}</div> : <MessageMarkdown content={message.content} />}
          </div>
        </div>
      ))}
      {loading ? <div className="loading-tip">{'AI \u6b63\u5728\u601d\u8003\uff0c\u8bf7\u7a0d\u5019...'}</div> : null}
      <div ref={chatEndRef} />
    </div>
  );
}

function Modal({ title, children, onClose }) {
  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-card" onClick={(event) => event.stopPropagation()}>
        <div className="modal-header">
          <h3>{title}</h3>
          <button type="button" className="ghost-btn" onClick={onClose}>{'\u5173\u95ed'}</button>
        </div>
        {children}
      </div>
    </div>
  );
}

function InfoRow({ label, value }) {
  return (
    <div className="info-row">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function CollapsibleSection({ title, children, defaultOpen = false, className = '' }) {
  return (
    <details className={`collapsible-card ${className}`.trim()} open={defaultOpen}>
      <summary className="collapsible-head">
        <span className="decision-card-title">{title}</span>
      </summary>
      <div className="collapsible-body">{children}</div>
    </details>
  );
}

function DecisionWorkbenchCard({ title, subtitle, children, collapsible = false, defaultOpen = true }) {
  if (collapsible) {
    return (
      <CollapsibleSection title={title} defaultOpen={defaultOpen} className="decision-card collapsible-decision-card">
        <div className="decision-subtext collapsible-subtitle">{subtitle}</div>
        {children}
      </CollapsibleSection>
    );
  }
  return (
    <div className="decision-card">
      <div className="decision-card-head">
        <div className="decision-card-title">{title}</div>
        <div className="decision-subtext">{subtitle}</div>
      </div>
      {children}
    </div>
  );
}

function RecordFieldCard({ label, value }) {
  return (
    <div className="record-field-card">
      <div className="summary-label">{label}</div>
      <div className="summary-value">{value || '\u6682\u65e0'}</div>
    </div>
  );
}

function SoapSection({ title, items, collapsible = false }) {
  if (collapsible) {
    return (
      <CollapsibleSection title={title} defaultOpen className="soap-card collapsible-soap-card">
        <ul className="soap-list scroll-box compact-scroll">
          {(items || []).map((item, index) => <li key={`${title}-${index}`}>{item}</li>)}
        </ul>
      </CollapsibleSection>
    );
  }
  return (
    <div className="soap-card">
      <div className="soap-title">{title}</div>
      <ul className="soap-list">
        {(items || []).map((item, index) => <li key={`${title}-${index}`}>{item}</li>)}
      </ul>
    </div>
  );
}

export default App;
