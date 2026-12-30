package org.halachicconverter;

import android.content.res.Configuration;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;

import org.kivy.android.PythonActivity;
import org.libsdl.app.SDLActivity;

/**
 * The app's screen: Kivy's usual one, with the phone's Back key passed to the app as Escape.
 *
 * Some keypad phones report their keypad as a game controller (it has a
 * D-pad), so SDL turns Back into a controller button that the app never sees, and Back did
 * nothing. Catching it here, before SDL, makes Back work on every phone. The app then
 * closes an open list, or goes to the home screen (main.py, on_back).
 */
public class HalachicActivity extends PythonActivity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // On keypad phones the system navigation bar wastes space: the physical keys do the same thing
        if (getResources().getConfiguration().keyboard == Configuration.KEYBOARD_12KEY) {
            getWindow().getDecorView().setSystemUiVisibility(
                getWindow().getDecorView().getSystemUiVisibility()
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
        }
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (event.getKeyCode() == KeyEvent.KEYCODE_BACK) {
            try {
                if (event.getAction() == KeyEvent.ACTION_DOWN) {
                    if (event.getRepeatCount() == 0) {
                        SDLActivity.onNativeKeyDown(KeyEvent.KEYCODE_ESCAPE);
                    }
                } else if (event.getAction() == KeyEvent.ACTION_UP) {
                    SDLActivity.onNativeKeyUp(KeyEvent.KEYCODE_ESCAPE);
                }
                return true;
            } catch (Throwable e) {
                // The app hasn't started yet: Back works as usual
            }
        }
        return super.dispatchKeyEvent(event);
    }
}
