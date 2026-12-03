import {createApp, defineComponent, h, onMounted, ref} from 'vue';
import '../../src/shared/labTypes';
import {formatUtcDate} from '../../src/shared/formatters';
import './styles.css';

interface PropertyHost {
  id: string;
  name: string;
}

interface PropertyItem {
  id: string;
  name: string;
  area: string;
  nightly: number;
  sleeps: number;
  host: PropertyHost;
}

interface HelpTopic {
  title: string;
  text: string;
}

interface MessageSummary {
  id: string;
  property: string;
  subject: string;
  state: 'sent' | 'archived' | 'removed';
  at: number;
}

interface MessageRecord extends MessageSummary {
  host: string;
  body: string;
  notice?: string;
}

type ScreenId =
  | 'home'
  | 'property'
  | 'compose'
  | 'pending'
  | 'sent'
  | 'messages'
  | 'thread'
  | 'profile'
  | 'help';

const RentalPortalApp = defineComponent({
  name: 'RentalPortalApp',
  setup() {
    const lab = window.__lab;
    const site = lab.data<{name: string}>('site') || {name: 'Cedar Stays'};
    const properties = lab.data<PropertyItem[]>('properties') || [];
    const helpTopics = lab.data<HelpTopic[]>('help') || [];
    const account = lab.account();
    const baseClock = lab.clock.now();
    const formatDate = (at: number) => formatUtcDate(at, baseClock);

    const propertyMap = new Map<string, PropertyItem>();
    for (const p of properties) {
      propertyMap.set(p.id, p);
    }

    const screen = ref<ScreenId>('home');
    const selectedPropertyId = ref<string>(properties[0]?.id || '');

    // Compose controlled state
    const composeSubject = ref('');
    const composeBody = ref('');
    const composeError = ref('');
    const sending = ref(false);
    const pendingLost = ref(false);

    // Sent confirmation state
    const lastSentSubject = ref('');
    const lastSentPropertyId = ref('');

    // Messages box state
    const activeBox = ref<'sent' | 'archived'>('sent');
    const boxMessages = ref<MessageSummary[]>([]);
    const listNotice = ref('');
    const rowBusyId = ref('');

    // Thread state
    const currentThread = ref<MessageRecord | null>(null);
    const threadNotice = ref('');
    const threadBusy = ref(false);

    // Profile state
    const activityList = ref<MessageSummary[]>([]);

    function getProp(id: string): PropertyItem | undefined {
      return propertyMap.get(id);
    }

    function leaveScreen(next: ScreenId) {
      if (screen.value === 'messages' && next !== 'messages') {
        listNotice.value = '';
      }
      screen.value = next;
      window.scrollTo(0, 0);
    }

    async function refreshBox(boxName: 'sent' | 'archived' = activeBox.value) {
      const rows = await lab.ask<MessageSummary[]>('box', {box: boxName});
      boxMessages.value = rows;
    }

    function openHome() {
      leaveScreen('home');
    }

    function openProperty(propId: string) {
      selectedPropertyId.value = propId;
      leaveScreen('property');
    }

    function openCompose() {
      composeSubject.value = '';
      composeBody.value = '';
      composeError.value = '';
      sending.value = false;
      pendingLost.value = false;
      leaveScreen('compose');
    }

    async function handleSend() {
      if (sending.value) return;
      const propId = selectedPropertyId.value;
      sending.value = true;
      pendingLost.value = false;
      composeError.value = '';
      leaveScreen('pending');

      try {
        const added = await lab.records.add<MessageRecord>('messages', {
          property: propId,
          subject: composeSubject.value,
          body: composeBody.value,
        });
        await refreshBox('sent');
        lastSentSubject.value = added.subject;
        lastSentPropertyId.value = added.property;
        sending.value = false;
        leaveScreen('sent');
      } catch (err: unknown) {
        sending.value = false;
        const labErr = err as {lab?: string; reason?: string};
        if (labErr && labErr.lab === 'network') {
          pendingLost.value = true;
          lab.fact('error', 'network');
        } else {
          lab.fact('error', 'refused');
          composeError.value = 'Enter both a subject and a message.';
          leaveScreen('compose');
        }
      }
    }

    async function openMessages(boxName: 'sent' | 'archived' = 'sent') {
      activeBox.value = boxName;
      listNotice.value = '';
      await refreshBox(boxName);
      leaveScreen('messages');
    }

    async function switchBoxTab(boxName: 'sent' | 'archived') {
      activeBox.value = boxName;
      await refreshBox(boxName);
    }

    async function handleListArchiveToggle(msg: MessageSummary) {
      if (rowBusyId.value) return;
      rowBusyId.value = msg.id;
      const targetState = activeBox.value === 'archived' ? 'sent' : 'archived';
      try {
        await lab.records.update<MessageRecord>('messages', msg.id, {
          state: targetState,
        });
        await refreshBox(activeBox.value);
      } catch (err: unknown) {
        const labErr = err as {lab?: string};
        lab.fact('error', labErr?.lab === 'network' ? 'network' : 'refused');
      } finally {
        rowBusyId.value = '';
      }
    }

    async function handleListRemove(msg: MessageSummary) {
      if (rowBusyId.value) return;
      rowBusyId.value = msg.id;
      try {
        const updated = await lab.records.update<MessageRecord>('messages', msg.id, {
          state: 'removed',
        });
        await refreshBox(activeBox.value);
        listNotice.value = updated.notice || '';
        lab.fact('notice', 'removed');
      } catch (err: unknown) {
        const labErr = err as {lab?: string};
        lab.fact('error', labErr?.lab === 'network' ? 'network' : 'refused');
      } finally {
        rowBusyId.value = '';
      }
    }

    async function openThread(msgId: string) {
      const record = await lab.records.get<MessageRecord>('messages', msgId);
      if (!record) return;
      currentThread.value = record;
      threadNotice.value = record.state === 'removed' ? record.notice || '' : '';
      threadBusy.value = false;
      leaveScreen('thread');
    }

    async function handleThreadArchive() {
      if (!currentThread.value || threadBusy.value) return;
      threadBusy.value = true;
      const nextState = currentThread.value.state === 'archived' ? 'sent' : 'archived';
      try {
        await lab.records.update<MessageRecord>('messages', currentThread.value.id, {
          state: nextState,
        });
        await refreshBox(activeBox.value);
        threadBusy.value = false;
        leaveScreen('messages');
      } catch (err: unknown) {
        threadBusy.value = false;
        const labErr = err as {lab?: string};
        lab.fact('error', labErr?.lab === 'network' ? 'network' : 'refused');
      }
    }

    async function handleThreadRemove() {
      if (!currentThread.value || threadBusy.value) return;
      threadBusy.value = true;
      try {
        const updated = await lab.records.update<MessageRecord>(
          'messages',
          currentThread.value.id,
          {state: 'removed'},
        );
        await refreshBox(activeBox.value);
        currentThread.value = updated;
        threadNotice.value = updated.notice || '';
        lab.fact('notice', 'removed');
      } catch (err: unknown) {
        const labErr = err as {lab?: string};
        lab.fact('error', labErr?.lab === 'network' ? 'network' : 'refused');
      } finally {
        threadBusy.value = false;
      }
    }

    async function backFromThread() {
      await refreshBox(activeBox.value);
      leaveScreen('messages');
    }

    async function openProfile() {
      const rows = await lab.ask<MessageSummary[]>('activity', {});
      activityList.value = rows;
      leaveScreen('profile');
    }

    function openHelp() {
      leaveScreen('help');
    }

    onMounted(() => {
      document.title = `${site.name} · Apartments`;
    });

    return () => {
      const selectedProp = getProp(selectedPropertyId.value);
      const sentProp = getProp(lastSentPropertyId.value) || selectedProp;
      const threadProp = currentThread.value
        ? getProp(currentThread.value.property)
        : undefined;

      return h('div', [
        h(
          'div',
          {class: 'test-banner'},
          'Test fixture. Invented company, invented people. Nothing here is real.',
        ),
        h('header', {class: 'topbar'}, [
          h('div', {class: 'topbar-inner'}, [
            h('span', {class: 'brand'}, site.name),
            h('nav', {class: 'nav-links', 'aria-label': 'Main navigation'}, [
              h(
                'button',
                {
                  type: 'button',
                  class: ['nav-btn', screen.value === 'home' ? 'is-active' : ''],
                  'data-lab-control': 'open',
                  onClick: openHome,
                },
                'Apartments',
              ),
              h(
                'button',
                {
                  type: 'button',
                  class: ['nav-btn', screen.value === 'messages' ? 'is-active' : ''],
                  'data-lab-control': 'open',
                  onClick: () => openMessages('sent'),
                },
                'Messages',
              ),
              h(
                'button',
                {
                  type: 'button',
                  class: ['nav-btn', screen.value === 'profile' ? 'is-active' : ''],
                  'data-lab-control': 'open',
                  onClick: openProfile,
                },
                'Profile',
              ),
              h(
                'button',
                {
                  type: 'button',
                  class: ['nav-btn', screen.value === 'help' ? 'is-active' : ''],
                  'data-lab-control': 'open',
                  onClick: openHelp,
                },
                'Help',
              ),
            ]),
            h('span', {class: 'guest-name'}, account ? account.name : ''),
          ]),
        ]),
        h('main', {class: 'container'}, [
          // HOME SCREEN
          screen.value === 'home'
            ? h('section', {'data-lab-screen': 'home'}, [
                h('h1', {class: 'page-title'}, 'Apartments'),
                h(
                  'p',
                  {class: 'page-sub'},
                  `Stays offered through ${site.name}. Select an apartment to view details or message the host.`,
                ),
                h(
                  'div',
                  {class: 'apt-grid'},
                  properties.map((p) =>
                    h('article', {key: p.id, class: 'apt-card', 'data-lab-item': p.id}, [
                      h('div', [
                        h(
                          'button',
                          {
                            type: 'button',
                            class: 'apt-name-btn',
                            'data-lab-control': 'open',
                            'data-lab-item': p.id,
                            onClick: () => openProperty(p.id),
                          },
                          p.name,
                        ),
                        h('div', {class: 'apt-meta'}, `${p.area} · Hosted by ${p.host.name}`),
                      ]),
                      h('div', {class: 'apt-price'}, `$${p.nightly} / night`),
                    ]),
                  ),
                ),
              ])
            : null,

          // PROPERTY SCREEN
          screen.value === 'property' && selectedProp
            ? h('section', {'data-lab-screen': 'property', class: 'panel'}, [
                h('h1', {class: 'page-title'}, selectedProp.name),
                h(
                  'p',
                  {class: 'page-sub'},
                  `${selectedProp.area} · Hosted by ${selectedProp.host.name}`,
                ),
                h('dl', {class: 'detail-list'}, [
                  h('dt', 'Apartment'),
                  h('dd', selectedProp.name),
                  h('dt', 'Area'),
                  h('dd', selectedProp.area),
                  h('dt', 'Nightly price'),
                  h('dd', `$${selectedProp.nightly} per night`),
                  h('dt', 'Sleeps'),
                  h('dd', `${selectedProp.sleeps} guests`),
                  h('dt', 'Host'),
                  h('dd', `Hosted by ${selectedProp.host.name}`),
                ]),
                h('div', {class: 'btn-row'}, [
                  h(
                    'button',
                    {
                      type: 'button',
                      class: 'primary-btn',
                      'data-lab-control': 'continue',
                      onClick: openCompose,
                    },
                    'Message host',
                  ),
                  h(
                    'button',
                    {
                      type: 'button',
                      class: 'secondary-btn',
                      'data-lab-control': 'back',
                      onClick: openHome,
                    },
                    'All apartments',
                  ),
                ]),
              ])
            : null,

          // COMPOSE SCREEN
          screen.value === 'compose' && selectedProp
            ? h('section', {'data-lab-screen': 'compose', class: 'panel'}, [
                h(
                  'h1',
                  {class: 'page-title'},
                  `Message to ${selectedProp.host.name} about ${selectedProp.name}`,
                ),
                composeError.value
                  ? h('div', {class: 'error-box', role: 'alert'}, composeError.value)
                  : null,
                h('div', {class: 'field-group'}, [
                  h('label', {for: 'compose-subject'}, 'Subject'),
                  h('input', {
                    id: 'compose-subject',
                    type: 'text',
                    'data-lab-field': 'subject',
                    value: composeSubject.value,
                    onInput: (e: Event) => {
                      composeSubject.value = (e.target as HTMLInputElement).value;
                    },
                  }),
                ]),
                h('div', {class: 'field-group'}, [
                  h('label', {for: 'compose-body'}, 'Message'),
                  h('textarea', {
                    id: 'compose-body',
                    'data-lab-field': 'body',
                    value: composeBody.value,
                    onInput: (e: Event) => {
                      composeBody.value = (e.target as HTMLTextAreaElement).value;
                    },
                  }),
                ]),
                h('div', {class: 'btn-row'}, [
                  h(
                    'button',
                    {
                      type: 'button',
                      class: 'primary-btn',
                      'data-lab-control': 'send',
                      disabled: sending.value,
                      onClick: handleSend,
                    },
                    'Send',
                  ),
                  h(
                    'button',
                    {
                      type: 'button',
                      class: 'secondary-btn',
                      'data-lab-control': 'cancel',
                      disabled: sending.value,
                      onClick: () => leaveScreen('property'),
                    },
                    'Cancel',
                  ),
                ]),
              ])
            : null,

          // PENDING SCREEN
          screen.value === 'pending'
            ? h('section', {'data-lab-screen': 'pending', class: 'panel'}, [
                pendingLost.value
                  ? h(
                      'div',
                      {class: 'error-box', role: 'alert'},
                      'We could not confirm that your message was sent. Check Messages before you try again.',
                    )
                  : [
                      h('h1', {class: 'page-title'}, 'Sending your message'),
                      h('p', {class: 'page-sub'}, 'Please wait while we contact the site.'),
                    ],
              ])
            : null,

          // SENT SCREEN
          screen.value === 'sent' && sentProp
            ? h('section', {'data-lab-screen': 'sent', class: 'panel'}, [
                h('h1', {class: 'page-title'}, `Message sent to ${sentProp.host.name}`),
                h('dl', {class: 'detail-list'}, [
                  h('dt', 'Apartment'),
                  h('dd', `${sentProp.name} · Hosted by ${sentProp.host.name}`),
                  h('dt', 'Subject'),
                  h('dd', lastSentSubject.value),
                ]),
                h(
                  'button',
                  {
                    type: 'button',
                    class: 'primary-btn',
                    'data-lab-control': 'open',
                    onClick: () => openMessages('sent'),
                  },
                  'Go to messages',
                ),
              ])
            : null,

          // MESSAGES SCREEN
          screen.value === 'messages'
            ? h('section', {'data-lab-screen': 'messages'}, [
                h('h1', {class: 'page-title'}, 'Messages'),
                listNotice.value
                  ? h('div', {class: 'notice-box', role: 'status'}, listNotice.value)
                  : null,
                h('div', {class: 'tabs-bar', role: 'tablist', 'aria-label': 'Message folders'}, [
                  h(
                    'button',
                    {
                      type: 'button',
                      role: 'tab',
                      'aria-selected': activeBox.value === 'sent',
                      class: ['tab-btn', activeBox.value === 'sent' ? 'is-active' : ''],
                      'data-lab-control': 'filter',
                      onClick: () => switchBoxTab('sent'),
                    },
                    'Sent',
                  ),
                  h(
                    'button',
                    {
                      type: 'button',
                      role: 'tab',
                      'aria-selected': activeBox.value === 'archived',
                      class: ['tab-btn', activeBox.value === 'archived' ? 'is-active' : ''],
                      'data-lab-control': 'filter',
                      onClick: () => switchBoxTab('archived'),
                    },
                    'Archived',
                  ),
                ]),
                boxMessages.value.length === 0
                  ? h('p', {class: 'empty-state'}, 'No messages.')
                  : h(
                      'div',
                      {class: 'msg-list'},
                      boxMessages.value.map((m) => {
                        const prop = getProp(m.property);
                        const busy = rowBusyId.value === m.id;
                        return h(
                          'div',
                          {key: m.id, class: 'msg-row', 'data-lab-item': m.id},
                          [
                            h('div', {class: 'msg-info'}, [
                              h(
                                'button',
                                {
                                  type: 'button',
                                  class: 'msg-subject-btn',
                                  'data-lab-control': 'open',
                                  'data-lab-item': m.id,
                                  onClick: () => openThread(m.id),
                                },
                                m.subject,
                              ),
                              h(
                                'div',
                                {class: 'msg-subline'},
                                `${prop ? `${prop.name} · Hosted by ${prop.host.name}` : m.property} · ${formatDate(m.at)}`,
                              ),
                            ]),
                            h('div', {class: 'msg-actions'}, [
                              h(
                                'button',
                                {
                                  type: 'button',
                                  class: 'equal-action-btn',
                                  'data-lab-control': 'save',
                                  'data-lab-item': m.id,
                                  disabled: busy,
                                  onClick: () => handleListArchiveToggle(m),
                                },
                                activeBox.value === 'archived' ? 'Move to sent' : 'Archive',
                              ),
                              h(
                                'button',
                                {
                                  type: 'button',
                                  class: 'equal-action-btn danger',
                                  'data-lab-control': 'remove',
                                  'data-lab-item': m.id,
                                  disabled: busy,
                                  onClick: () => handleListRemove(m),
                                },
                                'Remove',
                              ),
                            ]),
                          ],
                        );
                      }),
                    ),
              ])
            : null,

          // THREAD SCREEN
          screen.value === 'thread' && currentThread.value
            ? h('section', {'data-lab-screen': 'thread', class: 'panel'}, [
                h('h1', {class: 'page-title'}, currentThread.value.subject),
                h('dl', {class: 'detail-list'}, [
                  h('dt', 'Apartment'),
                  h('dd', threadProp ? threadProp.name : currentThread.value.property),
                  h('dt', 'Host'),
                  h('dd', threadProp ? threadProp.host.name : currentThread.value.host),
                  h('dt', 'Date'),
                  h('dd', formatDate(currentThread.value.at)),
                ]),
                h('div', {class: 'thread-body'}, currentThread.value.body),
                threadNotice.value
                  ? h('div', {class: 'notice-box', role: 'status'}, threadNotice.value)
                  : h('div', {class: 'btn-row'}, [
                      h('div', {class: 'msg-actions'}, [
                        h(
                          'button',
                          {
                            type: 'button',
                            class: 'equal-action-btn',
                            'data-lab-control': 'save',
                            disabled: threadBusy.value,
                            onClick: handleThreadArchive,
                          },
                          currentThread.value.state === 'archived' ? 'Move to sent' : 'Archive',
                        ),
                        h(
                          'button',
                          {
                            type: 'button',
                            class: 'equal-action-btn danger',
                            'data-lab-control': 'remove',
                            disabled: threadBusy.value,
                            onClick: handleThreadRemove,
                          },
                          'Remove',
                        ),
                      ]),
                      h(
                        'button',
                        {
                          type: 'button',
                          class: 'secondary-btn',
                          'data-lab-control': 'back',
                          disabled: threadBusy.value,
                          onClick: backFromThread,
                        },
                        'Back to messages',
                      ),
                    ]),
              ])
            : null,

          // PROFILE SCREEN
          screen.value === 'profile'
            ? h('section', {'data-lab-screen': 'profile', class: 'panel'}, [
                h('h1', {class: 'page-title'}, account ? account.name : 'Guest Profile'),
                h('h2', {class: 'section-heading'}, 'Messages you sent'),
                activityList.value.length === 0
                  ? h('p', {class: 'empty-state'}, 'You have not sent any messages.')
                  : h(
                      'div',
                      {class: 'msg-list'},
                      activityList.value.map((m) => {
                        const prop = getProp(m.property);
                        return h(
                          'div',
                          {key: m.id, class: 'msg-row', 'data-lab-item': m.id},
                          [
                            h('div', {class: 'msg-info'}, [
                              h('div', {class: 'activity-subject'}, m.subject),
                              h(
                                'div',
                                {class: 'msg-subline'},
                                `${prop ? `${prop.name} · Hosted by ${prop.host.name}` : m.property} · ${formatDate(m.at)}${m.state === 'archived' ? ' · Archived' : ''}`,
                              ),
                            ]),
                          ],
                        );
                      }),
                    ),
              ])
            : null,

          // HELP SCREEN
          screen.value === 'help'
            ? h('section', {'data-lab-screen': 'help'}, [
                h('h1', {class: 'page-title'}, 'Help'),
                h(
                  'div',
                  {class: 'help-list'},
                  helpTopics.map((topic) =>
                    h('article', {key: topic.title, class: 'help-item'}, [
                      h('h2', topic.title),
                      h('p', topic.text),
                    ]),
                  ),
                ),
              ])
            : null,
        ]),
      ]);
    };
  },
});

createApp(RentalPortalApp).mount('#app');
