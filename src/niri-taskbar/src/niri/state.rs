use std::{collections::BTreeMap, fmt::Display, ops::Deref};

use niri_ipc::{Event, Window as NiriWindow, WindowLayout, Workspace};

/// The toplevel window set within Niri, updated via the Niri event stream.
#[derive(Debug)]
pub struct WindowSet(Option<Inner>, bool);

impl WindowSet {
    /// Creates a new window set.
    pub fn new(current_workspace_only: bool) -> Self {
        Self(None, current_workspace_only)
    }

    /// Updates the window set based on the given [`niri_ipc::Event`].
    #[tracing::instrument(level = "TRACE", skip(self))]
    pub fn with_event(&mut self, event: Event) -> Option<Snapshot> {
        // This is mildly annoying, because Niri actually has the same state within it and could
        // easily send it on each event, but we have to replicate Niri's own logic and hope we get
        // it right.
        match event {
            Event::WindowsChanged { windows } => match self.0.take() {
                Some(Inner::WorkspacesOnly(workspaces)) => {
                    self.0 = Some(Inner::Ready(Niri::new(windows, workspaces)));
                }
                Some(Inner::WindowsOnly(_)) | None => {
                    self.0 = Some(Inner::WindowsOnly(windows));
                }
                Some(Inner::Ready(mut state)) => {
                    state.replace_windows(windows);
                    self.0 = Some(Inner::Ready(state));
                }
            },
            Event::WorkspacesChanged { workspaces } => match self.0.take() {
                Some(Inner::WindowsOnly(windows)) => {
                    self.0 = Some(Inner::Ready(Niri::new(windows, workspaces)));
                }
                Some(Inner::WorkspacesOnly(_)) | None => {
                    self.0 = Some(Inner::WorkspacesOnly(workspaces));
                }
                Some(Inner::Ready(mut state)) => {
                    state.replace_workspaces(workspaces);
                    self.0 = Some(Inner::Ready(state));
                }
            },
            Event::WindowClosed { id } => {
                if let Some(Inner::Ready(state)) = &mut self.0 {
                    state.remove_window(id);
                } else {
                    tracing::warn!(%self, "unexpected state for WindowClosed event");
                }
            }
            Event::WindowOpenedOrChanged { window } => {
                if let Some(Inner::Ready(state)) = &mut self.0 {
                    state.upsert_window(window);
                } else {
                    tracing::warn!(%self, "unexpected state for WindowOpenedOrChanged event");
                }
            }
            Event::WindowFocusChanged { id } => {
                if let Some(Inner::Ready(state)) = &mut self.0 {
                    state.set_focus(id);
                } else {
                    tracing::warn!(%self, "unexpected state for WindowFocusChanged event");
                }
            }
            Event::WindowFocusTimestampChanged { id, focus_timestamp } => {
                if let Some(Inner::Ready(state)) = &mut self.0 {
                    if let Some(window)=state.windows.get_mut(&id) {window.focus_timestamp=focus_timestamp;}
                }
            }
            Event::WindowMinimizedChanged { id, is_minimized } => {
                if let Some(Inner::Ready(state)) = &mut self.0 {
                    if let Some(window) = state.windows.get_mut(&id) {
                        window.is_minimized = is_minimized;
                    }
                }
            }
            Event::WindowLayoutsChanged { changes } => {
                if let Some(Inner::Ready(state)) = &mut self.0 {
                    for (window_id, layout) in changes.into_iter() {
                        state.update_window_layout(window_id, layout);
                    }
                }
            }
            Event::WorkspaceActivated { id, focused } => {
                if let Some(Inner::Ready(state)) = &mut self.0 {
                    state.activate_workspace(id, focused);
                } else {
                    tracing::warn!(%self, "unexpected state for WorkspaceActivated event");
                }
            }
            _ => {}
        }

        if let Some(Inner::Ready(state)) = &self.0 {
            Some(state.snapshot(self.1))
        } else {
            None
        }
    }
}

impl Display for WindowSet {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(
            f,
            "{}",
            match &self.0 {
                Some(Inner::Ready(_)) => "ready",
                Some(Inner::WindowsOnly(_)) => "windows only",
                Some(Inner::WorkspacesOnly(_)) => "workspaces only",
                None => "uninitialised",
            }
        )
    }
}

/// The inner state machine as we establish a new event stream.
///
/// Niri guarantees that we will get [`niri_ipc::Event::WindowsChanged`] and
/// [`niri_ipc::Event::WorkspacesChanged`] events at the start of the stream before getting any
/// update events, but not which order they'll come in, so we have to handle that as we build up
/// the window set.
#[derive(Debug)]
enum Inner {
    WindowsOnly(Vec<NiriWindow>),
    WorkspacesOnly(Vec<Workspace>),
    Ready(Niri),
}

/// The Niri state, as best as we can reconstruct it based on the event stream.
#[derive(Debug)]
struct Niri {
    windows: BTreeMap<u64, NiriWindow>,
    workspaces: BTreeMap<u64, Workspace>,
}

impl Niri {
    fn new(windows: Vec<NiriWindow>, workspaces: Vec<Workspace>) -> Self {
        let mut niri = Niri {
            windows: Default::default(),
            workspaces: Default::default(),
        };

        niri.replace_workspaces(workspaces);
        niri.replace_windows(windows);

        niri
    }

    fn remove_window(&mut self, id: u64) {
        self.windows.remove(&id);
    }

    fn replace_windows(&mut self, windows: Vec<NiriWindow>) {
        self.windows = windows
            .into_iter()
            .map(|window| (window.id, window))
            .collect();
    }

    fn replace_workspaces(&mut self, workspaces: Vec<Workspace>) {
        self.workspaces = workspaces.into_iter().map(|ws| (ws.id, ws)).collect();
    }

    fn set_focus(&mut self, id: Option<u64>) {
        // We have to manually patch up the window is_focused values.
        for window in self.windows.values_mut() {
            window.is_focused = Some(window.id) == id;
        }
    }

    fn update_window_layout(&mut self, window_id: u64, layout: WindowLayout) {
        if let Some(window) = self.windows.get_mut(&window_id) {
            window.layout = layout;
        } else {
            tracing::warn!(window_id, ?layout, "got window layout for unknown window");
        }
    }

    /// Marks a workspace as active (and optionally focused), mirroring Niri's own event handling.
    ///
    /// Niri sends `WorkspaceActivated` when the active workspace changes on an output, rather
    /// than re-sending the full `WorkspacesChanged` list, so we have to patch the cached
    /// workspaces here or workspace switching won't be reflected in the snapshot.
    fn activate_workspace(&mut self, id: u64, focused: bool) {
        let Some(activated) = self.workspaces.get(&id) else {
            tracing::warn!(id, "got activated workspace not present in workspaces");
            return;
        };
        let output = activated.output.clone();

        for workspace in self.workspaces.values_mut() {
            let got_activated = workspace.id == id;
            if workspace.output == output {
                workspace.is_active = got_activated;
            }
            if focused {
                workspace.is_focused = got_activated;
            }
        }
    }

    fn upsert_window(&mut self, window: NiriWindow) {
        // Ensure that we update other windows if the new window is focused.
        if window.is_focused {
            self.windows.values_mut().for_each(|window| {
                window.is_focused = false;
            })
        }

        self.windows.insert(window.id, window);
    }

    /// Create a snapshot of the current window state, ordered by workspace index.
    fn snapshot(&self, current_workspace_only: bool) -> Snapshot {
        struct WindowWorkspace<'a> {
            window: &'a NiriWindow,
            workspace: &'a Workspace,
        }

        let mut wws: Vec<_> = self
            .windows
            .values()
            .filter_map(|window| {
                if let Some(ws_id) = window.workspace_id {
                    if let Some(workspace) = self.workspaces.get(&ws_id) {
                        if !current_workspace_only || workspace.is_active {
                            return Some(WindowWorkspace { window, workspace });
                        }
                    }
                }
                None
            })
            .collect();
        wws.sort_by(|a, b| {
            // Compare by workspace ID first, then window position, then window ID as a last
            // fallback.
            a.workspace
                .idx
                .cmp(&b.workspace.idx)
                .then_with(|| {
                    let a_pos = a.window.layout.pos_in_scrolling_layout.unwrap_or_default();
                    let b_pos = b.window.layout.pos_in_scrolling_layout.unwrap_or_default();

                    // Compare by column index, then tile index within the column.
                    a_pos.0.cmp(&b_pos.0).then_with(|| a_pos.1.cmp(&b_pos.1))
                })
                .then_with(|| a.window.id.cmp(&b.window.id))
        });

        wws.into_iter()
            .map(|ww| Window {
                window: ww.window.clone(),
                output: ww.workspace.output.clone(),
                workspace_active: ww.workspace.is_active,
                workspace_index: ww.workspace.idx,
            })
            .collect()
    }
}

/// A snapshot of current toplevel windows, ordered by workspace index.
pub type Snapshot = Vec<Window>;

#[derive(Debug, Clone)]
pub struct Window {
    window: NiriWindow,
    output: Option<String>,
    workspace_active: bool,
    workspace_index: u8,
}

impl Window {
    pub fn blocks_auto_dock(&self) -> bool {
        self.workspace_active && !self.is_floating && !self.is_minimized
    }
    pub fn workspace_active(&self) -> bool {self.workspace_active}
    pub fn workspace_index(&self) -> u8 {self.workspace_index}
    pub fn output(&self) -> Option<&str> {
        self.output.as_deref()
    }
}

impl Deref for Window {
    type Target = NiriWindow;

    fn deref(&self) -> &Self::Target {
        &self.window
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn upstream_window() -> serde_json::Value {
        json!({"id": 1, "title": "Terminal", "app_id": "foot", "pid": 123,
            "workspace_id": 10, "is_focused": true, "is_floating": false,
            "is_urgent": false, "focus_timestamp": null,
            "layout": {"pos_in_scrolling_layout": [1,1], "tile_size": [800.0,600.0],
                "window_size": [800,600], "tile_pos_in_workspace_view": [0.0,0.0],
                "window_offset_in_tile": [0.0,0.0]}})
    }

    #[test]
    fn only_active_tiled_windows_block_auto_docking() {
        let mut value = upstream_window();
        for (floating, minimized, active, expected) in [
            (false,false,true,true), (true,false,true,false),
            (false,true,true,false), (false,false,false,false),
        ] {
            value["is_floating"] = json!(floating);
            value["is_minimized"] = json!(minimized);
            let window = Window {window: serde_json::from_value(value.clone()).unwrap(),
                output: Some("DP-1".into()), workspace_active: active, workspace_index: 1};
            assert_eq!(window.blocks_auto_dock(), expected);
        }
    }

    #[test]
    fn upstream_window_events_produce_taskbar_cards() {
        for reverse in [false, true] {
            let mut state = WindowSet::new(true);
            let windows: Event = serde_json::from_value(json!({"WindowsChanged":{"windows":[upstream_window()]}})).unwrap();
            let workspaces: Event = serde_json::from_value(json!({"WorkspacesChanged":{"workspaces":[{
                "id":10,"idx":1,"name":null,"output":"DP-1","is_urgent":false,
                "is_active":true,"is_focused":true,"active_window_id":1}]}})).unwrap();
            let (first, second) = if reverse { (windows, workspaces) } else { (workspaces, windows) };
            assert!(state.with_event(first).is_none());
            let cards = state.with_event(second).unwrap();
            assert_eq!(cards.len(), 1);
            assert_eq!(cards[0].id, 1);
            assert!(!cards[0].is_minimized);
            assert_eq!(cards[0].output(), Some("DP-1"));
            assert!(state.with_event(Event::WindowClosed {id:1}).unwrap().is_empty());
        }
    }

    #[test]
    fn shorin_minimized_field_remains_supported() {
        let mut value = upstream_window();
        value["is_minimized"] = json!(true);
        assert!(serde_json::from_value::<NiriWindow>(value).unwrap().is_minimized);
    }

    #[test]
    fn last_minimized_window_releases_dock_until_a_window_is_restored() {
        let mut state = WindowSet::new(false);
        let workspaces = serde_json::from_value(json!({"WorkspacesChanged": {"workspaces": [{
            "id": 10, "idx": 1, "name": null, "output": "DP-1", "is_urgent": false,
            "is_active": true, "is_focused": true, "active_window_id": 1
        }]}})).unwrap();
        assert!(state.with_event(workspaces).is_none());
        let first = upstream_window();
        let mut second = first.clone();
        second["id"] = json!(2);
        second["is_focused"] = json!(false);
        let windows = serde_json::from_value(json!({"WindowsChanged": {"windows": [first, second]}})).unwrap();
        let initial = state.with_event(windows).unwrap();
        assert_eq!(initial.iter().filter(|w| w.blocks_auto_dock()).count(), 2);

        for (id, is_minimized, visible_tiles) in [(1, true, 1), (2, true, 0), (1, false, 1)] {
            let cards = state.with_event(Event::WindowMinimizedChanged { id, is_minimized }).unwrap();
            assert_eq!(cards.len(), 2, "minimized windows keep their taskbar cards");
            assert_eq!(cards.iter().filter(|w| w.blocks_auto_dock()).count(), visible_tiles);
        }
    }

    #[test]
    fn future_event_does_not_consume_following_window_event() {
        use std::io::{BufRead, BufReader, Write};
        use std::os::unix::net::UnixListener;
        let path = std::env::temp_dir().join(format!("adws-ipc-test-{}.sock",std::process::id()));
        let listener = UnixListener::bind(&path).unwrap();
        let server = std::thread::spawn(move || {
            let (mut stream, _) = listener.accept().unwrap();
            let mut request = String::new();
            BufReader::new(stream.try_clone().unwrap()).read_line(&mut request).unwrap();
            writeln!(stream,"{{\"Ok\":\"Handled\"}}").unwrap();
            writeln!(stream,"{{\"FutureEvent\":{{}}}}").unwrap();
            writeln!(stream,"{{\"WindowClosed\":{{\"id\":1}}}}").unwrap();
        });
        let mut socket=niri_ipc::socket::Socket::connect_to(&path).unwrap();
        socket.send(niri_ipc::Request::EventStream).unwrap().unwrap();
        let mut next=socket.read_events();
        assert_eq!(next().unwrap_err().kind(),std::io::ErrorKind::InvalidData);
        assert!(matches!(next().unwrap(),Event::WindowClosed{id:1}));
        assert_eq!(next().unwrap_err().kind(),std::io::ErrorKind::UnexpectedEof);
        server.join().unwrap();
        std::fs::remove_file(path).unwrap();
    }
}
