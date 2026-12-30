"""Drives the real widgets off-screen."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QPoint, QPointF, Qt, QTimer
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton

from calculator.ui.main_window import MainWindow
from calculator.ui.theme import SERIES, apply_theme

app = QApplication.instance() or QApplication([])
apply_theme(app)


class UiTest(unittest.TestCase):
    def setUp(self):
        self.window = MainWindow()
        self.window.show()
        QTest.qWait(50)
        self.sci, self.graph = self.window.scientific, self.window.graphing

    def tearDown(self):
        self.window.close()

    def click(self, *labels):
        buttons = {b.text(): b for b in self.sci.findChildren(QPushButton)}
        for label in labels:
            QTest.mouseClick(buttons[label], Qt.MouseButton.LeftButton)

    def type(self, text, enter=True):
        QTest.keyClicks(self.sci.entry, text)
        if enter:
            QTest.keyClick(self.sci.entry, Qt.Key.Key_Return)

    def test_keypad(self):
        self.click("sin", "3", "0", ")", "+", "2", "x²", "=")
        self.assertEqual(self.sci.entry.text(), "4.5")

    def test_every_key_inserts_something_valid(self):
        for label in ("cos", "tan", "asin", "acos", "atan", "ln", "log", "√", "|x|", "eˣ"):
            self.click("AC", label, "1", ")", "=")
            self.assertEqual(self.sci.error.text(), "", label)
        self.click("AC", "5", "n!", "÷", "2", "xʸ", "3", "−", "π", "×", "e", "+", "2", "EXP", "3",
                   "+", "4", "1/x", "%", "=")
        self.assertEqual(self.sci.error.text(), "")

    def test_keyboard_and_backspace(self):
        self.type("7*8+sin(", enter=False)
        QTest.keyClick(self.sci.entry, Qt.Key.Key_Backspace)
        self.assertEqual(self.sci.entry.text(), "7×8+")
        self.type("1")
        self.assertEqual(self.sci.entry.text(), "57")

    def test_continue_from_result(self):
        self.type("1/3")
        self.type("*3")
        self.assertEqual(self.sci.entry.text(), "1")
        self.type("0-5")
        self.click("x²", "=")
        self.assertEqual(self.sci.entry.text(), "25")
        self.type("42", enter=False)
        self.assertEqual(self.sci.entry.text(), "42")

    def test_editing_a_result(self):
        self.type("6+6")
        QTest.keyClick(self.sci.entry, Qt.Key.Key_Backspace)
        self.type("23", enter=False)
        self.assertEqual(self.sci.entry.text(), "123")

    def test_error_keeps_expression(self):
        self.type("1/0")
        self.assertEqual(self.sci.entry.text(), "1÷0")
        self.assertIn("zero", self.sci.error.text())

    def test_history_reuse_restores_ans_and_angle(self):
        self.type("0-4")
        self.type("+cos(0)")
        self.sci.angle.set_index(1)
        self.type("9")
        item = self.sci.history.item(1)
        rect = self.sci.history.visualItemRect(item)
        QTest.mouseClick(self.sci.history.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
        self.assertEqual(self.sci.entry.text(), "(-4)+cos(0)")
        self.assertEqual(self.sci.angle.index(), 0)
        self.type("")
        self.assertEqual(self.sci.entry.text(), "-3")

    def test_switching_modes_keeps_size(self):
        size = self.window.size()
        for index in (1, 0, 1):
            self.window.modes.set_index(index)
            QTest.qWait(20)
            self.assertEqual(self.window.size(), size)
            self.assertEqual(self.window.stack.currentIndex(), index)

    def open_graph(self):
        self.window.modes.set_index(1)
        QTest.qWait(60)
        return self.graph.canvas

    def test_plot_errors_do_not_affect_other_functions(self):
        self.open_graph()
        for text in ("sin(", "ln(0-x^2)", "1/x"):
            self.graph.add_row(text)
        QTest.keyClick(self.graph.rows[0].input, Qt.Key.Key_Return)
        QTest.qWait(60)
        messages = [row.message.text() for row in self.graph.rows]
        self.assertEqual(messages[:2] + messages[4:], ["", "", ""])
        self.assertIn("incomplete", messages[2])
        self.assertIn("Not defined", messages[3])
        self.assertEqual(len(self.graph.canvas.legend.labels), 4)
        legend = self.graph.canvas.legend
        self.assertGreater(legend.height(), 4 * 15)
        self.assertTrue(self.graph.canvas.rect().contains(legend.geometry()))

    def test_pan_zoom_reset(self):
        canvas = self.open_graph()
        center = canvas.rect().center()
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=center)
        QTest.mouseMove(canvas, center + QPoint(80, 0))
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=center + QPoint(80, 0))
        self.assertLess(canvas.x_range[0], -10)
        self.assertAlmostEqual(canvas.x_range[1] - canvas.x_range[0], 20)
        app.sendEvent(canvas, QWheelEvent(
            QPointF(center), QPointF(canvas.mapToGlobal(center)), QPoint(), QPoint(0, 120),
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase, False))
        self.assertLess(canvas.x_range[1] - canvas.x_range[0], 20)
        canvas.reset_view()
        self.assertEqual(canvas.x_range, (-10, 10))
        for factor in (0.1, 10):  # extreme zoom stops instead of failing
            for _ in range(40):
                canvas.zoom(factor)
            canvas._redraw()
            canvas.draw()

    def test_redraws_while_the_mouse_keeps_moving(self):
        canvas = self.open_graph()
        frames = []
        canvas.mpl_connect("draw_event", frames.append)
        center = canvas.rect().center()
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=center)
        timer = QTimer(interval=2)
        steps = iter(range(10**6))
        timer.timeout.connect(lambda: QTest.mouseMove(canvas, center + QPoint(next(steps) % 200, 0)))
        timer.start()
        QTest.qWait(400)
        timer.stop()
        self.assertGreater(len(frames), 5)

    def test_ranges(self):
        canvas = self.open_graph()
        fields = self.graph.ranges

        def enter(name, text):
            fields[name].selectAll()
            QTest.keyClicks(fields[name], text)
            QTest.keyClick(fields[name], Qt.Key.Key_Return)

        enter("x min", "20")
        self.assertIn("less than", self.graph.range_error.text())
        enter("x max", "10pi")
        self.assertEqual(self.graph.range_error.text(), "")
        self.assertEqual(canvas.x_range[0], 20)
        self.assertAlmostEqual(canvas.x_range[1], 31.4159265)
        enter("y max", "oops")
        self.assertIn("y max", self.graph.range_error.text())

    def test_add_and_remove_rows(self):
        self.open_graph()
        while self.graph.add_button.isEnabled():
            self.graph.add_button.click()
        self.assertEqual(sorted(r.color for r in self.graph.rows), sorted(SERIES))
        for row in list(self.graph.rows):
            self.graph.remove_row(row)
        self.assertEqual(len(self.graph.rows), 1)
        self.assertTrue(self.graph.canvas.legend.isHidden())


if __name__ == "__main__":
    unittest.main()
