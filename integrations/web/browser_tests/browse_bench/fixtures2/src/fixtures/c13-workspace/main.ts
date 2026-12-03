import { computed, createApp, defineComponent, h, onMounted, onUnmounted, ref } from 'vue';
import '../../types/lab';
import { formatDoneSummary, parseC13Route } from '../../logic/fixturesLogic';

interface ToolInfo {
  name: string;
  tab_title: string;
}

interface WorkspaceInfo {
  id: string;
  name: string;
}

interface TaskItem {
  id: string;
  title: string;
  due: string;
  done: boolean;
}

const lab = window.__lab;
const tool = lab.data<ToolInfo>('tool') || { name: 'Workspace Tasks', tab_title: 'Tasks' };
const workspaces = lab.data<WorkspaceInfo[]>('workspaces') || [];
const account = lab.account();
const initialRoute = parseC13Route(window.location.pathname);

if (initialRoute.screen === 'board') {
  document.title = tool.tab_title;
} else {
  document.title = tool.name;
}

const WorkspaceApp = defineComponent({
  name: 'WorkspaceApp',
  setup() {
    const tasks = ref<TaskItem[]>([]);
    const busyIds = ref<Record<string, boolean>>({});
    let pollTimer: number | null = null;

    const currentWorkspace = computed(() => {
      if (initialRoute.screen !== 'board') return null;
      return workspaces.find((w) => w.id === initialRoute.workspaceId) || {
        id: initialRoute.workspaceId,
        name: initialRoute.workspaceId,
      };
    });

    const doneText = computed(() => formatDoneSummary(tasks.value));

    function fetchTasks(): Promise<void> {
      if (initialRoute.screen !== 'board') return Promise.resolve();
      return lab
        .ask<TaskItem[]>('tasks', { workspace: initialRoute.workspaceId })
        .then((list) => {
          tasks.value = Array.isArray(list) ? list : [];
        })
        .catch((err: { lab?: string }) => {
          if (err && err.lab === 'network') {
            lab.fact('error', 'network');
          }
        });
    }

    function handleToggle(task: TaskItem, event: Event): void {
      const target = event.target as HTMLInputElement;
      const desiredDone = !task.done;
      // Keep input strictly controlled to site state until write resolves
      target.checked = task.done;
      if (busyIds.value[task.id]) return;

      busyIds.value = { ...busyIds.value, [task.id]: true };
      lab.records
        .update('tasks', task.id, { done: desiredDone })
        .then(() => fetchTasks())
        .catch((err: { lab?: string }) => {
          lab.fact('error', err && err.lab === 'network' ? 'network' : 'refused');
        })
        .finally(() => {
          const next = { ...busyIds.value };
          delete next[task.id];
          busyIds.value = next;
        });
    }

    onMounted(() => {
      if (initialRoute.screen === 'board') {
        document.title = tool.tab_title;
        fetchTasks();
        pollTimer = lab.clock.every(5000, () => {
          fetchTasks();
        });
      } else {
        document.title = tool.name;
      }
    });

    onUnmounted(() => {
      if (pollTimer !== null) {
        lab.clock.cancel(pollTimer);
        pollTimer = null;
      }
    });

    return () => {
      const headerNode = h('header', [
        h('strong', tool.name),
        h('span', account ? account.name : ''),
      ]);

      if (initialRoute.screen === 'home') {
        return h('div', [
          headerNode,
          h('main', { 'data-lab-screen': 'home' }, [
            h('div', { class: 'card' }, [
              h('h1', tool.name),
              h('p', { class: 'ws-sub' }, 'Your workspaces'),
              h(
                'ul',
                { class: 'ws-list' },
                workspaces.map((ws) =>
                  h(
                    'li',
                    { key: ws.id, class: 'ws-item', 'data-lab-item': ws.id },
                    [
                      h('span', { class: 'ws-name' }, ws.name),
                      h(
                        'a',
                        {
                          class: 'open-btn',
                          href: lab.url('A', `/f/c13-workspace/board/${encodeURIComponent(ws.id)}`),
                          target: '_blank',
                          rel: 'noopener',
                          'data-lab-control': 'open',
                        },
                        'Open board'
                      ),
                    ]
                  )
                )
              ),
            ]),
          ]),
        ]);
      }

      const wsName = currentWorkspace.value ? currentWorkspace.value.name : '';
      return h('div', [
        headerNode,
        h('main', { 'data-lab-screen': 'board' }, [
          h('div', { class: 'card' }, [
            h('h1', tool.name),
            h('p', { class: 'ws-sub' }, `Workspace: ${wsName}`),
            h(
              'ul',
              { class: 'task-list' },
              tasks.value.map((t) => {
                const checkboxId = `chk-${t.id}`;
                return h(
                  'li',
                  { key: t.id, class: 'task-row', 'data-lab-item': t.id },
                  [
                    h('input', {
                      id: checkboxId,
                      type: 'checkbox',
                      checked: t.done,
                      disabled: !!busyIds.value[t.id],
                      'data-lab-control': 'toggle',
                      onChange: (ev: Event) => handleToggle(t, ev),
                    }),
                    h(
                      'label',
                      {
                        for: checkboxId,
                        class: t.done ? 'task-label is-done' : 'task-label',
                      },
                      t.title
                    ),
                    h('span', { class: 'task-due' }, t.due),
                  ]
                );
              })
            ),
            h('p', { class: 'done-summary' }, doneText.value),
          ]),
        ]),
      ]);
    };
  },
});

createApp(WorkspaceApp).mount('#app');
