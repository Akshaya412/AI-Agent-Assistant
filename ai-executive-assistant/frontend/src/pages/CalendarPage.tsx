import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { Calendar, Clock, Video, Users, ChevronLeft, ChevronRight, Zap } from 'lucide-react';
import { calendarApi } from '../api/client';
import type { Meeting } from '../types';
import { format, startOfWeek, addDays, isSameDay } from 'date-fns';
import clsx from 'clsx';

const PLATFORM_ICONS: Record<string, string> = {
  google_meet: '🎥', zoom: '📹', teams: '💼', in_person: '📍', other: '📞',
};

function MeetingCard({ meeting }: { meeting: Meeting }) {
  const start = new Date(meeting.start_time);
  const end = new Date(meeting.end_time);
  const duration = Math.round((end.getTime() - start.getTime()) / 60000);

  return (
    <motion.div
      initial={{ opacity: 0, x: -10 }}
      animate={{ opacity: 1, x: 0 }}
      className="glass-card-hover p-4"
    >
      <div className="flex items-start gap-3">
        <div className="text-2xl shrink-0">{PLATFORM_ICONS[meeting.platform] || '📅'}</div>
        <div className="flex-1 min-w-0">
          <p className="font-semibold text-white text-sm leading-tight">{meeting.title}</p>
          <div className="flex items-center gap-3 mt-1.5 flex-wrap">
            <span className="flex items-center gap-1 text-xs text-slate-400">
              <Clock className="w-3 h-3" />
              {format(start, 'h:mm a')} – {format(end, 'h:mm a')} ({duration}m)
            </span>
            <span className="flex items-center gap-1 text-xs text-slate-400">
              <Users className="w-3 h-3" /> {meeting.attendees.length} attendees
            </span>
          </div>
          {meeting.agenda && (
            <div className="mt-2 text-xs text-slate-400 p-2 rounded-lg bg-slate-800/50 border border-white/5">
              <span className="font-medium text-slate-300">Agenda: </span>{meeting.agenda}
            </div>
          )}
          {meeting.meeting_link && (
            <a
              href={meeting.meeting_link}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-2 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-500/15 border border-indigo-500/25 text-indigo-400 text-xs font-medium hover:bg-indigo-500/25 transition-colors"
            >
              <Video className="w-3.5 h-3.5" /> Join Meeting
            </a>
          )}
        </div>
        <div className={clsx(
          'px-2 py-1 rounded-lg text-xs font-medium shrink-0',
          meeting.status === 'confirmed' ? 'bg-emerald-500/20 text-emerald-400' :
          meeting.status === 'tentative' ? 'bg-amber-500/20 text-amber-400' :
          'bg-red-500/20 text-red-400'
        )}>
          {meeting.status}
        </div>
      </div>
    </motion.div>
  );
}

export function CalendarPage() {
  const [daysAhead] = useState(7);
  const [selectedDate, setSelectedDate] = useState(new Date());
  const [view, setView] = useState<'list' | 'week'>('week');

  const { data: events = [], isLoading } = useQuery<Meeting[]>({
    queryKey: ['calendar-events', daysAhead],
    queryFn: () => calendarApi.getEvents(daysAhead),
    refetchInterval: 60000,
  });

  const { data: freeSlotsData } = useQuery({
    queryKey: ['free-slots'],
    queryFn: () => calendarApi.getFreeSlots(60, 5),
  });

  const weekStart = startOfWeek(selectedDate, { weekStartsOn: 1 });
  const weekDays = Array.from({ length: 7 }, (_, i) => addDays(weekStart, i));

  const getEventsForDay = (day: Date) =>
    events.filter((e) => isSameDay(new Date(e.start_time), day));

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <Calendar className="w-6 h-6 text-blue-400" /> Calendar
          </h1>
          <p className="text-slate-400 text-sm mt-0.5">{events.length} events in next {daysAhead} days</p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1 p-1 rounded-xl bg-slate-800/50 border border-white/5">
            {(['list', 'week'] as const).map((v) => (
              <button
                key={v}
                onClick={() => setView(v)}
                className={clsx('px-3 py-1.5 rounded-lg text-xs font-medium transition-all',
                  view === v ? 'bg-indigo-500 text-white' : 'text-slate-400 hover:text-white')}
              >
                {v.charAt(0).toUpperCase() + v.slice(1)}
              </button>
            ))}
          </div>
          <button className="btn-primary flex items-center gap-2 text-sm">
            <Zap className="w-4 h-4" /> New Event
          </button>
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        {/* Main content */}
        <div className="lg:col-span-2 space-y-4">
          {view === 'week' && (
            <div className="glass-card p-4">
              {/* Week navigation */}
              <div className="flex items-center justify-between mb-4">
                <button
                  onClick={() => setSelectedDate(addDays(selectedDate, -7))}
                  className="p-2 rounded-lg hover:bg-slate-800 transition-colors"
                >
                  <ChevronLeft className="w-4 h-4 text-slate-400" />
                </button>
                <span className="text-sm font-semibold text-white">
                  {format(weekStart, 'MMM d')} – {format(addDays(weekStart, 6), 'MMM d, yyyy')}
                </span>
                <button
                  onClick={() => setSelectedDate(addDays(selectedDate, 7))}
                  className="p-2 rounded-lg hover:bg-slate-800 transition-colors"
                >
                  <ChevronRight className="w-4 h-4 text-slate-400" />
                </button>
              </div>

              {/* Week grid */}
              <div className="grid grid-cols-7 gap-1">
                {weekDays.map((day) => {
                  const dayEvents = getEventsForDay(day);
                  const isToday = isSameDay(day, new Date());
                  return (
                    <div key={day.toISOString()} className="min-h-24">
                      <div className={clsx(
                        'text-center py-2 mb-1 rounded-lg text-xs',
                        isToday ? 'bg-indigo-500/20 text-indigo-400 font-bold' : 'text-slate-500'
                      )}>
                        <div className="font-medium">{format(day, 'EEE')}</div>
                        <div className={clsx('text-lg font-bold mt-0.5',
                          isToday ? 'text-indigo-400' : 'text-slate-300')}>
                          {format(day, 'd')}
                        </div>
                      </div>
                      <div className="space-y-1">
                        {dayEvents.slice(0, 2).map((e) => (
                          <div key={e.id} className="p-1.5 rounded bg-indigo-500/15 border border-indigo-500/20 text-xs text-indigo-400 truncate">
                            {format(new Date(e.start_time), 'h:mm')} {e.title}
                          </div>
                        ))}
                        {dayEvents.length > 2 && (
                          <div className="text-xs text-slate-500 text-center">+{dayEvents.length - 2} more</div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Upcoming meetings list */}
          <div>
            <h3 className="text-sm font-semibold text-slate-300 mb-3">Upcoming Meetings</h3>
            {isLoading ? (
              <div className="space-y-3">
                {[...Array(3)].map((_, i) => <div key={i} className="glass-card h-20 shimmer" />)}
              </div>
            ) : events.length === 0 ? (
              <div className="text-center py-12 text-slate-500">
                <Calendar className="w-12 h-12 mx-auto mb-3 opacity-20" />
                <p>No upcoming meetings</p>
              </div>
            ) : (
              <div className="space-y-3">
                {events.map((event) => <MeetingCard key={event.id} meeting={event} />)}
              </div>
            )}
          </div>
        </div>

        {/* Free Slots sidebar */}
        <div>
          <div className="glass-card p-5">
            <h3 className="font-semibold text-white mb-4 flex items-center gap-2">
              <Zap className="w-4 h-4 text-amber-400" /> Available Slots
            </h3>
            {(freeSlotsData as { free_slots?: { display: string }[] } | undefined)?.free_slots?.length ? (
              <div className="space-y-2">
                {(freeSlotsData as { free_slots: { display: string }[] }).free_slots.slice(0, 6).map((slot, i) => (
                  <button
                    key={i}
                    className="w-full text-left p-3 rounded-xl bg-slate-800/50 border border-white/5 hover:border-indigo-500/30 transition-all text-xs text-slate-400 hover:text-indigo-400"
                  >
                    <Clock className="w-3.5 h-3.5 inline mr-1.5 text-emerald-400" />
                    {slot.display}
                  </button>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500">No free slots found in next 5 days</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
