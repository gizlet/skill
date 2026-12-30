//! Platform-specific background windowing and App Nap prevention.

use std::ffi::c_void;

/// Holds the platform activity assertion preventing background frame throttling
/// (macOS App Nap) for the lifetime of the windowed background session.
pub struct BackgroundGuard {
    #[cfg(target_os = "macos")]
    process_info: *mut c_void,
    #[cfg(target_os = "macos")]
    activity: *mut c_void,
}

#[cfg(target_os = "macos")]
mod macos {
    use super::BackgroundGuard;
    use std::ffi::{c_char, c_int, c_void};

    const GLFW_COCOA_MENUBAR: c_int = 0x0005_1002;
    // NSActivityUserInitiatedAllowingIdleSystemSleep | NSActivityLatencyCritical
    const ACTIVITY_OPTIONS: u64 = 0x00FF_FFFF | 0xFF_0000_0000;

    #[link(name = "objc")]
    unsafe extern "C" {
        fn objc_getClass(name: *const c_char) -> *mut c_void;
        fn sel_registerName(name: *const c_char) -> *mut c_void;
        fn objc_msgSend();
        fn objc_autoreleasePoolPush() -> *mut c_void;
        fn objc_autoreleasePoolPop(pool: *mut c_void);
        fn objc_retain(obj: *mut c_void) -> *mut c_void;
        fn objc_release(obj: *mut c_void);
    }

    unsafe extern "C" {
        fn glfwInitHint(hint: c_int, value: c_int);
    }

    pub fn prepare_background() -> BackgroundGuard {
        unsafe {
            // Leave NSApp activation policy untouched so GLFW does not claim
            // Dock presence, menu bar, or foreground focus.
            glfwInitHint(GLFW_COCOA_MENUBAR, 0);

            let pool = objc_autoreleasePoolPush();
            let msg0: unsafe extern "C" fn(*mut c_void, *mut c_void) -> *mut c_void =
                std::mem::transmute(objc_msgSend as *const ());
            let msg_str: unsafe extern "C" fn(
                *mut c_void,
                *mut c_void,
                *const c_char,
            ) -> *mut c_void = std::mem::transmute(objc_msgSend as *const ());
            let msg_begin: unsafe extern "C" fn(
                *mut c_void,
                *mut c_void,
                u64,
                *mut c_void,
            ) -> *mut c_void = std::mem::transmute(objc_msgSend as *const ());

            let process_info_cls = objc_getClass(c"NSProcessInfo".as_ptr());
            let process_info = msg0(process_info_cls, sel_registerName(c"processInfo".as_ptr()));
            let ns_string_cls = objc_getClass(c"NSString".as_ptr());
            let reason = msg_str(
                ns_string_cls,
                sel_registerName(c"stringWithUTF8String:".as_ptr()),
                c"Gizlet background game rendering".as_ptr(),
            );
            let (retained_info, retained_activity) = if !process_info.is_null() && !reason.is_null()
            {
                let activity = msg_begin(
                    process_info,
                    sel_registerName(c"beginActivityWithOptions:reason:".as_ptr()),
                    ACTIVITY_OPTIONS,
                    reason,
                );
                if !activity.is_null() {
                    (objc_retain(process_info), objc_retain(activity))
                } else {
                    (std::ptr::null_mut(), std::ptr::null_mut())
                }
            } else {
                (std::ptr::null_mut(), std::ptr::null_mut())
            };
            objc_autoreleasePoolPop(pool);
            BackgroundGuard {
                process_info: retained_info,
                activity: retained_activity,
            }
        }
    }

    pub fn order_window_back(ns_window: *mut c_void) {
        if ns_window.is_null() {
            return;
        }
        unsafe {
            let msg_ptr: unsafe extern "C" fn(*mut c_void, *mut c_void, *mut c_void) =
                std::mem::transmute(objc_msgSend as *const ());
            msg_ptr(
                ns_window,
                sel_registerName(c"orderBack:".as_ptr()),
                std::ptr::null_mut(),
            );
        }
    }

    pub fn end_activity(process_info: *mut c_void, activity: *mut c_void) {
        if process_info.is_null() || activity.is_null() {
            return;
        }
        unsafe {
            let pool = objc_autoreleasePoolPush();
            let msg_ptr: unsafe extern "C" fn(*mut c_void, *mut c_void, *mut c_void) =
                std::mem::transmute(objc_msgSend as *const ());
            msg_ptr(
                process_info,
                sel_registerName(c"endActivity:".as_ptr()),
                activity,
            );
            objc_release(activity);
            objc_release(process_info);
            objc_autoreleasePoolPop(pool);
        }
    }
}

#[cfg(target_os = "macos")]
impl Drop for BackgroundGuard {
    fn drop(&mut self) {
        macos::end_activity(self.process_info, self.activity);
    }
}

/// Configures the windowing backend before `InitWindow` so the process never
/// steals foreground focus or gets throttled by App Nap.
pub fn prepare_background() -> BackgroundGuard {
    #[cfg(target_os = "macos")]
    {
        macos::prepare_background()
    }
    #[cfg(not(target_os = "macos"))]
    {
        BackgroundGuard {}
    }
}

/// Sends a newly created window behind active foreground windows without
/// minimizing it, so window capture stays live while the user keeps working.
pub fn order_window_back(window_handle: *mut c_void) {
    #[cfg(target_os = "macos")]
    {
        macos::order_window_back(window_handle);
    }
    #[cfg(not(target_os = "macos"))]
    {
        let _ = window_handle;
    }
}
