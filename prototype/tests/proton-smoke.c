#include <windows.h>

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR command, int show)
{
    (void)instance;
    (void)previous;
    (void)command;
    (void)show;
    return MessageBoxW(NULL, L"This Win32 program is running under Proton in Ace AIO OS.",
                       L"Ace AIO OS Proton check", MB_OK | MB_ICONINFORMATION) == IDOK ? 0 : 1;
}