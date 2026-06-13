import { useState } from 'react';
import { useQuery, useMutation } from '@tanstack/react-query';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Mail, RefreshCw, Filter, ChevronDown, ChevronUp,
  Star, AlertTriangle, CheckCircle, Send, Bot
} from 'lucide-react';
import { emailsApi } from '../api/client';
import type { Email } from '../types';
import { formatDistanceToNow } from 'date-fns';
import clsx from 'clsx';
import toast from 'react-hot-toast';

function PriorityBadge({ score }: { score: number }) {
  const color = score >= 90 ? 'priority-critical' : score >= 70 ? 'priority-high' : score >= 40 ? 'priority-medium' : 'priority-low';
  const label = score >= 90 ? 'Critical' : score >= 70 ? 'High' : score >= 40 ? 'Medium' : 'Low';
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-medium border ${color}`}>
      {score >= 90 && <AlertTriangle className="w-3 h-3" />}
      {label} · {score.toFixed(0)}
    </span>
  );
}

function EmailCard({ email }: { email: Email }) {
  const [expanded, setExpanded] = useState(false);

  const sentimentIcon = {
    urgent: '🔴', frustrated: '😤', positive: '😊', negative: '😕', neutral: '😐',
  }[email.sentiment || 'neutral'] || '📧';

  return (
    <motion.div
      layout
      className={clsx(
        'glass-card-hover overflow-hidden cursor-pointer',
        !email.is_read && 'border-accent-primary/20',
        email.priority_score >= 90 && 'border-red-500/30'
      )}
      onClick={() => setExpanded(!expanded)}
    >
      <div className="p-4">
        <div className="flex items-start gap-3">
          <div className="text-lg shrink-0 mt-0.5">{sentimentIcon}</div>
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              {!email.is_read && <div className="w-2 h-2 rounded-full bg-accent-primary shrink-0" />}
              <span className="text-sm font-semibold text-text-primary truncate flex-1">{email.subject}</span>
              <PriorityBadge score={email.priority_score} />
            </div>
            <div className="flex items-center gap-2 mt-1">
              <span className="text-xs text-text-secondary truncate">{email.sender}</span>
              <span className="text-xs text-text-muted">·</span>
              <span className="text-xs text-text-muted whitespace-nowrap">
                {email.received_at ? formatDistanceToNow(new Date(email.received_at), { addSuffix: true }) : '—'}
              </span>
            </div>
            {email.summary?.one_line ? (
              <div className="mt-2 flex items-start gap-2 p-2 rounded-lg bg-accent-primary/5 border border-accent-primary/10">
                <Bot className="w-3.5 h-3.5 text-accent-primary shrink-0 mt-0.5" />
                <p className="text-xs text-text-secondary">{email.summary.one_line}</p>
              </div>
            ) : email.snippet ? (
              <p className="mt-1.5 text-xs text-text-muted line-clamp-2">{email.snippet}</p>
            ) : null}
          </div>
          {expanded ? <ChevronUp className="w-4 h-4 text-text-muted shrink-0" /> : <ChevronDown className="w-4 h-4 text-text-muted shrink-0" />}
        </div>
      </div>

      {/* Expanded Content */}
      <AnimatePresence>
        {expanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden"
          >
            <div className="px-4 pb-4 pt-0 border-t border-border space-y-4">
              {/* Action Items */}
              {email.summary?.action_items && email.summary.action_items.length > 0 && (
                <div>
                  <p className="text-xs font-semibold text-text-secondary mb-2 flex items-center gap-1.5">
                    <CheckCircle className="w-3.5 h-3.5 text-emerald-400" /> Action Items
                  </p>
                  <ul className="space-y-1">
                    {email.summary.action_items.map((item, i) => (
                      <li key={i} className="text-xs text-text-secondary flex items-start gap-2">
                        <span className="text-accent-primary font-bold">→</span> {item}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Reply Suggestions */}
              {email.summary?.reply_executive && (
                <div>
                  <p className="text-xs font-semibold text-text-secondary mb-2 flex items-center gap-1.5">
                    <Bot className="w-3.5 h-3.5 text-accent-primary" /> AI Reply Suggestions
                  </p>
                  <div className="grid grid-cols-3 gap-2">
                    {['reply_executive', 'reply_formal', 'reply_casual'].map((type) => (
                      <button
                        key={type}
                        className="p-2 rounded-lg bg-background-elevated border border-border text-xs text-text-secondary hover:border-accent-primary/30 hover:text-accent-primary transition-all text-left"
                        onClick={(e) => { e.stopPropagation(); }}
                      >
                        <span className="font-medium block mb-1 capitalize">{type.replace('reply_', '')}</span>
                        <span className="line-clamp-2 opacity-70">{(email.summary as unknown as Record<string, string>)?.[type]?.slice(0, 50)}...</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Quick Reply */}
              <div className="flex gap-2">
                <button
                  className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-accent-primary/15 border border-accent-primary/25 text-accent-primary text-xs font-medium hover:bg-accent-primary/25 transition-colors"
                  onClick={(e) => { e.stopPropagation(); }}
                >
                  <Send className="w-3.5 h-3.5" /> Quick Reply
                </button>
                <button
                  className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-background-elevated border border-border text-text-muted text-xs hover:text-text-primary transition-colors"
                  onClick={(e) => { e.stopPropagation(); }}
                >
                  <Star className="w-3.5 h-3.5" /> Star
                </button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}

const CATEGORIES = ['All', 'critical', 'high_priority', 'medium_priority', 'low_priority', 'promotions'];

export function InboxPage() {
  const [category, setCategory] = useState('All');
  const [minPriority, setMinPriority] = useState(0);


  const { data: emails = [], isLoading, refetch } = useQuery<Email[]>({
    queryKey: ['emails', category, minPriority],
    queryFn: () => emailsApi.list({
      category: category === 'All' ? undefined : category,
      min_priority: minPriority,
    }),
    refetchInterval: 60000,
  });

  const syncMutation = useMutation({
    mutationFn: emailsApi.sync,
    onSuccess: (data) => {
      const count = data?.email_count || 0;
      if (count > 0) {
        toast.success(`🤖 Synced ${count} emails from Gmail — AI processing in background`);
      } else {
        toast.success('📭 No new emails found in your inbox');
      }
      // Refetch immediately (emails are now in DB from Phase 1)
      refetch();
      // Refetch again after AI enrichment has had time to process
      setTimeout(() => refetch(), 5000);
      setTimeout(() => refetch(), 15000);
      setTimeout(() => refetch(), 30000);
    },
    onError: (error: any) => {
      const detail = error?.response?.data?.detail || 'Email sync failed';
      if (error?.response?.status === 401) {
        toast.error(`🔑 ${detail}`);
      } else {
        toast.error(`❌ ${detail}`);
      }
    },
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-text-primary flex items-center gap-2">
            <Mail className="w-6 h-6 text-accent-primary" /> Inbox Intelligence
          </h1>
          <p className="text-text-muted text-sm mt-0.5">{emails.length} emails processed by AI</p>
        </div>
        <button
          onClick={() => syncMutation.mutate()}
          disabled={syncMutation.isPending}
          className="btn-primary flex items-center gap-2"
        >
          <RefreshCw className={`w-4 h-4 ${syncMutation.isPending ? 'animate-spin' : ''}`} />
          {syncMutation.isPending ? 'Syncing...' : 'Sync Emails'}
        </button>
      </div>

      {/* Filters */}
      <div className="flex items-center gap-3 flex-wrap">
        <div className="flex items-center gap-1 p-1 rounded-xl bg-background-elevated border border-border">
          {CATEGORIES.map((cat) => (
            <button
              key={cat}
              onClick={() => setCategory(cat)}
              className={clsx(
                'px-3 py-1.5 rounded-lg text-xs font-medium transition-all',
                category === cat
                  ? 'bg-accent-primary text-white shadow-glow'
                  : 'text-text-muted hover:text-text-primary'
              )}
            >
              {cat === 'All' ? 'All' : cat.replace('_', ' ').replace(/\b\w/g, c => c.toUpperCase())}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2 ml-auto">
          <Filter className="w-4 h-4 text-text-muted" />
          <span className="text-xs text-text-muted">Min priority:</span>
          <select
            value={minPriority}
            onChange={(e) => setMinPriority(Number(e.target.value))}
            className="input-field py-1.5 w-24 text-xs"
          >
            <option value={0}>All</option>
            <option value={50}>50+</option>
            <option value={70}>70+</option>
            <option value={90}>90+ (Critical)</option>
          </select>
        </div>
      </div>

      {/* Email List */}
      {isLoading ? (
        <div className="space-y-3">
          {[...Array(5)].map((_, i) => (
            <div key={i} className="glass-card p-4 h-24 shimmer" />
          ))}
        </div>
      ) : emails.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-20 text-text-muted">
          <Mail className="w-16 h-16 mb-4 opacity-20" />
          <p className="font-medium">No emails found</p>
          <p className="text-sm mt-1">Try syncing your inbox or changing filters</p>
        </div>
      ) : (
        <div className="space-y-3">
          {emails.map((email) => (
            <EmailCard key={email.id} email={email} />
          ))}
        </div>
      )}
    </div>
  );
}
