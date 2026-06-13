import { useState } from 'react';
import { motion } from 'framer-motion';
import { Settings, Smartphone, Link, Shield, Bot } from 'lucide-react';
import { useAuthStore } from '../stores';
import toast from 'react-hot-toast';

export function SettingsPage() {
  const { user } = useAuthStore();
  const [whatsapp, setWhatsapp] = useState(user?.whatsapp_number || '');
  const [priorityThreshold, setPriorityThreshold] = useState(90);
  const [noResponseHours, setNoResponseHours] = useState(4);

  const handleSave = () => {
    toast.success('Settings saved');
  };

  const sections = [
    {
      icon: Link,
      title: 'Connected Integrations',
      color: 'text-emerald-400',
      content: (
        <div className="space-y-3">
          {[
            { name: 'Gmail', icon: '📧', status: 'Connected' },
            { name: 'Google Calendar', icon: '📅', status: 'Connected' },
            { name: 'Google Contacts', icon: '👥', status: 'Connected' },
            { name: 'Google Drive', icon: '📁', status: 'Connected' },
            { name: 'WhatsApp (Twilio)', icon: '💬', status: whatsapp ? 'Configured' : 'Not Configured' },
            { name: 'Google Meet', icon: '🎥', status: 'Auto-detected' },
          ].map((integration) => (
            <div key={integration.name} className="flex items-center justify-between p-3 rounded-xl bg-background-elevated border border-border">
              <div className="flex items-center gap-3">
                <span className="text-xl">{integration.icon}</span>
                <span className="text-sm font-medium text-text-primary">{integration.name}</span>
              </div>
              <span className={`text-xs px-2 py-1 rounded-lg ${
                integration.status === 'Connected' || integration.status === 'Auto-detected'
                  ? 'bg-emerald-500/20 text-emerald-400'
                  : integration.status === 'Configured'
                  ? 'bg-blue-500/20 text-blue-400'
                  : 'bg-amber-500/20 text-amber-400'
              }`}>
                {integration.status}
              </span>
            </div>
          ))}
        </div>
      ),
    },
    {
      icon: Smartphone,
      title: 'WhatsApp Notifications',
      color: 'text-green-400',
      content: (
        <div className="space-y-4">
          <div>
            <label className="text-sm font-medium text-text-secondary block mb-2">WhatsApp Number</label>
            <input
              type="tel"
              placeholder="+1234567890"
              value={whatsapp}
              onChange={(e) => setWhatsapp(e.target.value)}
              className="input-field"
            />
            <p className="text-xs text-text-muted mt-1">Include country code (e.g., +1 for US)</p>
          </div>
          <div>
            <label className="text-sm font-medium text-text-secondary block mb-2">Priority Threshold</label>
            <div className="flex items-center gap-3">
              <input
                type="range"
                min={50}
                max={100}
                value={priorityThreshold}
                onChange={(e) => setPriorityThreshold(Number(e.target.value))}
                className="flex-1"
              />
              <span className="text-sm font-bold text-accent-primary w-8">{priorityThreshold}</span>
            </div>
            <p className="text-xs text-text-muted mt-1">Send WhatsApp alert when email priority exceeds this score</p>
          </div>
          <div>
            <label className="text-sm font-medium text-text-secondary block mb-2">No-Response Alert (Hours)</label>
            <input
              type="number"
              min={1}
              max={48}
              value={noResponseHours}
              onChange={(e) => setNoResponseHours(Number(e.target.value))}
              className="input-field"
            />
          </div>
        </div>
      ),
    },
    {
      icon: Bot,
      title: 'Agent Configuration',
      color: 'text-accent-primary',
      content: (
        <div className="space-y-3">
          {[
            { label: 'Auto-summarize emails', desc: 'AI summarizes emails above priority 40' },
            { label: 'Auto-extract tasks', desc: 'Extract tasks from emails above priority 50' },
            { label: 'Auto-detect meeting requests', desc: 'Scan emails for meeting scheduling intents' },
            { label: 'Daily morning briefing', desc: 'Receive AI-generated briefing at 7 AM' },
            { label: 'Weekly intelligence report', desc: 'Monday morning productivity report' },
            { label: 'Autonomous reminders', desc: 'Auto-create reminders for deadlines' },
          ].map((item) => (
            <div key={item.label} className="flex items-center justify-between p-3 rounded-xl bg-background-elevated border border-border">
              <div>
                <p className="text-sm font-medium text-text-primary">{item.label}</p>
                <p className="text-xs text-text-muted mt-0.5">{item.desc}</p>
              </div>
              <label className="relative inline-flex items-center cursor-pointer ml-3 shrink-0">
                <input type="checkbox" defaultChecked className="sr-only peer" />
                <div className="w-10 h-5 bg-background-card peer-checked:bg-accent-primary rounded-full peer transition-colors after:content-[''] after:absolute after:top-0.5 after:left-0.5 after:w-4 after:h-4 after:bg-white after:rounded-full after:transition-all peer-checked:after:translate-x-5" />
              </label>
            </div>
          ))}
        </div>
      ),
    },
    {
      icon: Shield,
      title: 'Security',
      color: 'text-red-400',
      content: (
        <div className="space-y-3">
          <div className="p-4 rounded-xl bg-background-elevated border border-border">
            <p className="text-sm font-medium text-text-primary">Google OAuth Status</p>
            <p className="text-xs text-emerald-400 mt-1">✓ Active — Tokens are encrypted and stored securely</p>
          </div>
          <div className="p-4 rounded-xl bg-background-elevated border border-border">
            <p className="text-sm font-medium text-text-primary">Data Encryption</p>
            <p className="text-xs text-text-muted mt-1">All OAuth tokens are encrypted at rest. Communications use TLS/SSL.</p>
          </div>
          <button className="w-full py-3 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400 text-sm hover:bg-red-500/20 transition-colors">
            Revoke Google Access
          </button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-bold text-text-primary flex items-center gap-2">
          <Settings className="w-6 h-6 text-text-muted" /> Settings
        </h1>
        <p className="text-text-muted text-sm mt-0.5">Configure your AI assistant preferences</p>
      </div>

      {sections.map((section, i) => (
        <motion.div
          key={section.title}
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: i * 0.1 }}
          className="glass-card p-6"
        >
          <h3 className="font-semibold text-text-primary mb-4 flex items-center gap-2">
            <section.icon className={`w-5 h-5 ${section.color}`} />
            {section.title}
          </h3>
          {section.content}
        </motion.div>
      ))}

      <div className="flex gap-3">
        <button onClick={handleSave} className="btn-primary">Save Settings</button>
        <button className="btn-secondary">Reset to Defaults</button>
      </div>
    </div>
  );
}
