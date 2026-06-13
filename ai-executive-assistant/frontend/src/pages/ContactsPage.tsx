import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { Users, Search, Star, Clock, Building, Mail, AlertCircle } from 'lucide-react';
import { contactsApi } from '../api/client';
import type { Contact } from '../types';
import { formatDistanceToNow } from 'date-fns';
import clsx from 'clsx';

function RelationshipRing({ score }: { score: number }) {
  const color = score >= 80 ? 'text-emerald-400' : score >= 50 ? 'text-blue-400' : score >= 30 ? 'text-amber-400' : 'text-red-400';
  return (
    <div className={`text-lg font-bold ${color}`}>{score.toFixed(0)}</div>
  );
}

function ContactCard({ contact }: { contact: Contact }) {
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      className={clsx(
        'glass-card-hover p-5',
        contact.is_vip && 'border-amber-500/30',
        contact.is_dormant && 'opacity-70'
      )}
    >
      {/* Avatar and basic info */}
      <div className="flex items-start gap-4">
        <div className="relative shrink-0">
          {contact.photo_url ? (
            <img src={contact.photo_url} alt={contact.name} className="w-12 h-12 rounded-xl object-cover" />
          ) : (
            <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-accent-primary/30 to-accent-secondary/30 flex items-center justify-center border border-accent-primary/20">
              <span className="text-lg font-bold text-accent-primary">{contact.name?.[0] || '?'}</span>
            </div>
          )}
          {contact.is_vip && (
            <div className="absolute -top-1 -right-1 w-5 h-5 rounded-full bg-amber-500 flex items-center justify-center">
              <Star className="w-3 h-3 text-white" />
            </div>
          )}
        </div>

        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <p className="font-semibold text-text-primary truncate">{contact.name}</p>
            {contact.follow_up_suggested && (
              <span className="px-1.5 py-0.5 rounded text-xs bg-blue-500/20 text-blue-400 border border-blue-500/20 shrink-0">Follow up</span>
            )}
          </div>
          {contact.position && (
            <p className="text-xs text-text-secondary mt-0.5">{contact.position}</p>
          )}
          {contact.company && (
            <p className="flex items-center gap-1 text-xs text-text-muted mt-0.5">
              <Building className="w-3 h-3" /> {contact.company}
            </p>
          )}
          <p className="flex items-center gap-1 text-xs text-text-muted mt-1">
            <Mail className="w-3 h-3" /> {contact.email}
          </p>
        </div>

        {/* Relationship Score */}
        <div className="text-center shrink-0">
          <RelationshipRing score={contact.relationship_score} />
          <p className="text-xs text-text-muted">Score</p>
        </div>
      </div>

      {/* Last interaction */}
      <div className="mt-4 pt-3 border-t border-border flex items-center justify-between">
        <span className="flex items-center gap-1 text-xs text-text-muted">
          <Clock className="w-3 h-3" />
          {contact.last_interaction
            ? `Last contact ${formatDistanceToNow(new Date(contact.last_interaction), { addSuffix: true })}`
            : 'No interaction recorded'}
        </span>
        {contact.is_dormant && (
          <span className="flex items-center gap-1 text-xs text-amber-400">
            <AlertCircle className="w-3 h-3" /> Dormant
          </span>
        )}
      </div>
    </motion.div>
  );
}

export function ContactsPage() {
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<'all' | 'vip' | 'dormant' | 'followup'>('all');

  const { data: contacts = [], isLoading } = useQuery<Contact[]>({
    queryKey: ['contacts', search, filter],
    queryFn: () => contactsApi.list({
      search: search || undefined,
      is_vip: filter === 'vip' ? true : undefined,
      is_dormant: filter === 'dormant' ? true : undefined,
    }),
    refetchInterval: 120000,
  });

  const displayContacts = filter === 'followup'
    ? contacts.filter(c => c.follow_up_suggested)
    : contacts;

  const vipCount = contacts.filter(c => c.is_vip).length;
  const dormantCount = contacts.filter(c => c.is_dormant).length;
  const followupCount = contacts.filter(c => c.follow_up_suggested).length;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-text-primary flex items-center gap-2">
            <Users className="w-6 h-6 text-emerald-400" /> Contacts
          </h1>
          <p className="text-text-muted text-sm mt-0.5">{contacts.length} contacts · AI relationship intelligence</p>
        </div>
      </div>

      {/* Stats Row */}
      <div className="grid grid-cols-4 gap-4">
        {[
          { label: 'Total', value: contacts.length, color: 'text-text-primary', bg: 'bg-background-elevated' },
          { label: 'VIP', value: vipCount, color: 'text-amber-400', bg: 'bg-amber-500/10' },
          { label: 'Dormant', value: dormantCount, color: 'text-red-400', bg: 'bg-red-500/10' },
          { label: 'Follow Up', value: followupCount, color: 'text-blue-400', bg: 'bg-blue-500/10' },
        ].map((s) => (
          <div key={s.label} className={`glass-card p-4 ${s.bg} border-border`}>
            <p className={`text-2xl font-bold ${s.color}`}>{s.value}</p>
            <p className="text-xs text-text-muted">{s.label}</p>
          </div>
        ))}
      </div>

      {/* Search & Filters */}
      <div className="flex items-center gap-3">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-text-muted" />
          <input
            type="text"
            placeholder="Search contacts..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="input-field pl-10"
          />
        </div>
        <div className="flex items-center gap-1 p-1 rounded-xl bg-background-elevated border border-border">
          {(['all', 'vip', 'dormant', 'followup'] as const).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={clsx(
                'px-3 py-1.5 rounded-lg text-xs font-medium transition-all capitalize',
                filter === f ? 'bg-accent-primary text-white' : 'text-text-muted hover:text-text-primary'
              )}
            >
              {f === 'followup' ? 'Follow Up' : f.charAt(0).toUpperCase() + f.slice(1)}
            </button>
          ))}
        </div>
      </div>

      {/* Contacts Grid */}
      {isLoading ? (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
          {[...Array(6)].map((_, i) => <div key={i} className="glass-card h-40 shimmer" />)}
        </div>
      ) : displayContacts.length === 0 ? (
        <div className="text-center py-20 text-text-muted">
          <Users className="w-16 h-16 mx-auto mb-4 opacity-20" />
          <p>No contacts found</p>
        </div>
      ) : (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
          {displayContacts.map((contact) => (
            <ContactCard key={contact.id} contact={contact} />
          ))}
        </div>
      )}
    </div>
  );
}
