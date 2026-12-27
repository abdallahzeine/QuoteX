//! Windows Job Object wrapper with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`.
//!
//! Assigning the Python backend child process to this Job Object guarantees
//! that closing the handle — OR a hard crash / `TerminateProcess` / `taskkill /F`
//! of `QuoteX.exe` — causes the Windows kernel to terminate Python and every
//! subprocess Python started, leaving zero orphan processes.

#[cfg(windows)]
mod imp {
    use std::mem::{size_of, zeroed};
    use std::os::windows::io::RawHandle;
    use std::ptr;
    use windows_sys::Win32::Foundation::{CloseHandle, HANDLE};
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation,
        SetInformationJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    };

    pub struct JobObject {
        handle: HANDLE,
    }

    // Win32 job handles are kernel handles safe to transfer across threads.
    unsafe impl Send for JobObject {}

    impl JobObject {
        pub fn new_kill_on_close() -> Result<Self, String> {
            unsafe {
                let handle = CreateJobObjectW(ptr::null(), ptr::null());
                if handle.is_null() {
                    return Err(format!(
                        "CreateJobObjectW failed: {}",
                        std::io::Error::last_os_error()
                    ));
                }

                let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = zeroed();
                info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;

                let ok = SetInformationJobObject(
                    handle,
                    JobObjectExtendedLimitInformation,
                    &info as *const _ as *const _,
                    size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
                );
                if ok == 0 {
                    let err = std::io::Error::last_os_error();
                    CloseHandle(handle);
                    return Err(format!("SetInformationJobObject failed: {err}"));
                }

                Ok(Self { handle })
            }
        }

        pub fn assign_process(&self, process_handle: RawHandle) -> Result<(), String> {
            unsafe {
                let ok = AssignProcessToJobObject(self.handle, process_handle as HANDLE);
                if ok == 0 {
                    return Err(format!(
                        "AssignProcessToJobObject failed: {}",
                        std::io::Error::last_os_error()
                    ));
                }
                Ok(())
            }
        }
    }

    impl Drop for JobObject {
        fn drop(&mut self) {
            if !self.handle.is_null() {
                unsafe {
                    CloseHandle(self.handle);
                }
                self.handle = ptr::null_mut();
            }
        }
    }
}

#[cfg(not(windows))]
mod imp {
    pub struct JobObject;

    impl JobObject {
        pub fn new_kill_on_close() -> Result<Self, String> {
            Ok(Self)
        }
    }
}

pub use imp::JobObject;

#[cfg(all(test, windows))]
mod tests {
    use super::*;
    use std::os::windows::io::AsRawHandle;
    use std::os::windows::process::CommandExt;
    use std::process::Command;
    use std::time::{Duration, Instant};

    const CREATE_NO_WINDOW: u32 = 0x0800_0000;

    #[test]
    fn dropping_job_object_terminates_assigned_child_process() {
        let job = JobObject::new_kill_on_close().expect("create job object");
        let mut child = Command::new("cmd.exe")
            .args(["/C", "ping -n 30 127.0.0.1 >nul"])
            .creation_flags(CREATE_NO_WINDOW)
            .spawn()
            .expect("spawn dummy child");

        job.assign_process(child.as_raw_handle())
            .expect("assign child to job");

        // Dropping the JobObject must kill the child process immediately.
        drop(job);

        let deadline = Instant::now() + Duration::from_secs(5);
        loop {
            if let Ok(Some(_)) = child.try_wait() {
                break;
            }
            assert!(
                Instant::now() < deadline,
                "Child process was not killed after JobObject dropped"
            );
            std::thread::sleep(Duration::from_millis(50));
        }
    }
}
