import sys
import os
import re
import time
import tty
import termios
import select
from pathlib import Path

VERSION = "1.5 ALPHA"

BUFFERS = {}



def read_tgs_key():
    if not sys.stdin.isatty():
        raise RuntimeError("Keyboard input requires an interactive terminal.")

    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)

    try:
        tty.setraw(fd)
        first = os.read(fd, 1)

        if first == b"\x1b":
            sequence = bytearray(first)

            if select.select([fd], [], [], 0.2)[0]:
                sequence.extend(os.read(fd, 1))

                if len(sequence) >= 2 and sequence[1] in (ord("["), ord("O")):
                    while len(sequence) < 32:
                        if not select.select([fd], [], [], 0.25)[0]:
                            break

                        next_byte = os.read(fd, 1)
                        if not next_byte:
                            break

                        sequence.extend(next_byte)

                        if 0x40 <= next_byte[0] <= 0x7e:
                            break

            sequence = bytes(sequence)

            if sequence == b"\x1b[200~":
                payload = bytearray()
                terminator = b"\x1b[201~"

                while True:
                    next_byte = os.read(fd, 1)
                    if not next_byte:
                        break

                    payload.extend(next_byte)

                    if payload.endswith(terminator):
                        del payload[-len(terminator):]
                        break

                pasted = payload.decode("utf-8", errors="replace")
                return "PASTE:" + pasted

            if sequence.startswith((b"\x1b[", b"\x1bO")):
                return {
                    b"A": "UP",
                    b"B": "DOWN",
                    b"C": "RIGHT",
                    b"D": "LEFT",
                }.get(sequence[-1:], "ESC")

            return "ESC"

        return {
            b"\r": "ENTER",
            b"\n": "ENTER",
            b"\x7f": "BACKSPACE",
            b"\x08": "BACKSPACE",
            b"\x0f": "CTRL_O",
            b"\x18": "CTRL_X",
            b"\t": "TAB",
            b"\x03": "CTRL_C",
            b" ": "SPACE",
        }.get(first, first.decode("utf-8", errors="replace"))

    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)

def error(line_number, message):
    print(f"TGS ERROR at line {line_number}: {message}")
    return "error"


def find_block_end(lines, start):
    depth = 0

    for i in range(start, len(lines)):
        command = lines[i][1].strip()

        if command.endswith("{"):
            depth += 1
        elif command == "}":
            depth -= 1

            if depth == 0:
                return i

    return -1


def collect_functions(lines):
    functions = {}
    main = []
    i = 0

    while i < len(lines):
        line_number, raw = lines[i]
        command = raw.strip()

        match = re.fullmatch(
            r'function ([A-Za-z_][A-Za-z0-9_]*)\s*\{',
            command
        )

        if match:
            name = match.group(1)
            end = find_block_end(lines, i)

            if end == -1:
                raise ValueError(
                    f"line {line_number}: Function '{name}' has no closing brace."
                )

            if name in functions:
                raise ValueError(
                    f"line {line_number}: Function '{name}' is already defined."
                )

            functions[name] = lines[i + 1:end]
            i = end + 1
        else:
            main.append(lines[i])
            i += 1

    return main, functions


def execute(lines, variables, functions, depth=0, loop_depth=0):
    if depth > 100:
        return error(1, "Maximum function call depth exceeded.")

    i = 0

    while i < len(lines):
        line_number, raw = lines[i]

        if "\t" in raw:
            return error(line_number, "Tabs are not allowed.")

        indentation = len(raw) - len(raw.lstrip(" "))

        if indentation % 3 != 0:
            return error(
                line_number,
                "Indentation must use multiples of 3 spaces."
            )

        command = raw.strip()

        if not command or command.startswith("#"):
            i += 1
            continue

        if command == "exit":
            if loop_depth > 0:
                return error(
                    line_number,
                    "'exit' cannot be used inside a loop."
                )

            print("TGS: Program terminated.")
            return "exit"

        if command == "}":
            return error(line_number, "Unexpected closing brace.")

        # Same-tick block
        if command == "runsametick{":
            end = find_block_end(lines, i)

            if end == -1:
                return error(line_number, "Missing closing brace.")

            result = execute(
                lines[i + 1:end],
                variables,
                functions,
                depth,
                loop_depth
            )

            if result != "normal":
                return result

            i = end + 1
            continue

        # Counted loops
        if command.startswith("Loop"):
            match = re.fullmatch(r'Loop\s+(\S+)\s*\{', command)

            if not match:
                return error(line_number, "Invalid loop syntax.")

            count_text = match.group(1)

            if not count_text.isdigit():
                return error(
                    line_number,
                    "Loop count must be a positive integer."
                )

            count = int(count_text)

            if count == 0:
                return error(
                    line_number,
                    "Loop count must be greater than 0."
                )

            end = find_block_end(lines, i)

            if end == -1:
                return error(line_number, "Loop has no closing brace.")

            body = lines[i + 1:end]

            for _ in range(count):
                result = execute(
                    body,
                    variables,
                    functions,
                    depth,
                    loop_depth + 1
                )

                if result != "normal":
                    return result

            i = end + 1
            continue

        # Conditional loops, optionally with a repetition limit
        if command.startswith("loop if"):
            match = re.fullmatch(
                r'loop if "([A-Za-z_][A-Za-z0-9_]*)"="([^"]*)"(?:\s+(\S+))?\s*\{',
                command
            )

            if not match:
                return error(line_number, "Invalid conditional loop syntax.")

            variable_name = match.group(1)
            expected_value = match.group(2)
            limit_text = match.group(3)

            limit = None

            if limit_text is not None:
                if not limit_text.isdigit():
                    return error(
                        line_number,
                        "Loop limit must be a positive integer."
                    )

                limit = int(limit_text)

                if limit == 0:
                    return error(
                        line_number,
                        "Loop limit must be greater than 0."
                    )

            end = find_block_end(lines, i)

            if end == -1:
                return error(
                    line_number,
                    "Conditional loop has no closing brace."
                )

            body = lines[i + 1:end]
            repetitions = 0

            while True:
                # Check the condition before every repetition
                if str(variables.get(variable_name, "")) != expected_value:
                    break

                if limit is not None and repetitions >= limit:
                    break

                result = execute(
                    body,
                    variables,
                    functions,
                    depth,
                    loop_depth + 1
                )

                if result != "normal":
                    return result

                repetitions += 1

            i = end + 1
            continue

        # Function calls
        match = re.fullmatch(
            r'runfunction ([A-Za-z_][A-Za-z0-9_]*)',
            command
        )

        if match:
            name = match.group(1)

            if name not in functions:
                return error(
                    line_number,
                    f"Function '{name}' does not exist."
                )

            result = execute(
                functions[name],
                variables,
                functions,
                depth + 1,
                loop_depth
            )

            if result != "normal":
                return result

            i += 1
            continue

        # Individual keyboard input
        if command == "getkey":
            try:
                variables["_last_answer"] = read_tgs_key()
            except (OSError, RuntimeError) as exception:
                return error(line_number, str(exception))

            i += 1
            continue

        # File handling: all paths are restricted to ~/TGS
        def resolve_tgs_file(filename):
            root = (Path.home() / "TGS").resolve()
            target = (root / filename).resolve()

            if target == root or root not in target.parents:
                raise ValueError("File path must stay inside ~/TGS.")

            return target


        # TGS text-buffer features
        match = re.fullmatch(
            r'bufferopen="([A-Za-z_][A-Za-z0-9_]*)" (?:"([^"]+)"|env"([A-Za-z_][A-Za-z0-9_]*)")',
            command
        )

        if match:
            name, literal_filename, environment_name = match.groups()
            filename = literal_filename if literal_filename is not None else os.environ.get(environment_name)

            if not filename:
                return error(line_number, "Editor filename was not supplied.")

            try:
                target = resolve_tgs_file(filename)

                if target.exists() and not target.is_file():
                    return error(line_number, "Buffer path is not a file.")

                target.parent.mkdir(parents=True, exist_ok=True)

                if not target.exists():
                    target.touch()

                content = target.read_text(encoding="utf-8")
                BUFFERS[name] = {
                    "text": content,
                    "cursor": len(content),
                    "path": target
                }
                variables["editor_active"] = "1"
                sys.stdout.write("\033[?2004h")
                sys.stdout.flush()
            except (OSError, UnicodeError, ValueError) as exception:
                return error(line_number, str(exception))

            i += 1
            continue

        match = re.fullmatch(
            r'bufferinput="([A-Za-z_][A-Za-z0-9_]*)" var"([A-Za-z_][A-Za-z0-9_]*)"',
            command
        )

        if match:
            name, key_variable = match.groups()

            if name not in BUFFERS:
                return error(line_number, "Buffer does not exist.")
            if key_variable not in variables:
                return error(line_number, f"Variable '{key_variable}' does not exist.")

            buffer = BUFFERS[name]
            key = str(variables[key_variable])
            content = buffer["text"]
            cursor = buffer["cursor"]

            if key.startswith("PASTE:"):
                pasted = key[len("PASTE:"):]
                pasted = pasted.replace("\r\n", "\n").replace("\r", "\n")
                buffer["text"] = content[:cursor] + pasted + content[cursor:]
                buffer["cursor"] = cursor + len(pasted)
            elif key == "CTRL_X":
                sys.stdout.write("\033[?2004l")
                sys.stdout.flush()
                variables["editor_active"] = "0"
            elif key == "CTRL_O":
                try:
                    buffer["path"].parent.mkdir(parents=True, exist_ok=True)
                    buffer["path"].write_text(content, encoding="utf-8")
                    variables["editor_saved"] = "1"
                except (OSError, UnicodeError) as exception:
                    return error(line_number, str(exception))
            elif key == "LEFT":
                buffer["cursor"] = max(0, cursor - 1)
            elif key == "RIGHT":
                buffer["cursor"] = min(len(content), cursor + 1)
            elif key == "UP" or key == "DOWN":
                line_start = content.rfind("\n", 0, cursor) + 1
                column = cursor - line_start

                if key == "UP":
                    if line_start > 0:
                        previous_end = line_start - 1
                        previous_start = content.rfind("\n", 0, previous_end) + 1
                        buffer["cursor"] = min(previous_start + column, previous_end)
                else:
                    current_end = content.find("\n", cursor)
                    if current_end == -1:
                        current_end = len(content)
                    if current_end < len(content):
                        next_start = current_end + 1
                        next_end = content.find("\n", next_start)
                        if next_end == -1:
                            next_end = len(content)
                        buffer["cursor"] = min(next_start + column, next_end)
            elif key == "BACKSPACE":
                if cursor > 0:
                    buffer["text"] = content[:cursor - 1] + content[cursor:]
                    buffer["cursor"] = cursor - 1
            elif key == "ENTER":
                buffer["text"] = content[:cursor] + "\n" + content[cursor:]
                buffer["cursor"] = cursor + 1
            elif key == "SPACE":
                buffer["text"] = content[:cursor] + " " + content[cursor:]
                buffer["cursor"] = cursor + 1
            elif len(key) == 1 and key.isprintable():
                buffer["text"] = content[:cursor] + key + content[cursor:]
                buffer["cursor"] = cursor + 1

            i += 1
            continue

        match = re.fullmatch(
            r'bufferdraw="([A-Za-z_][A-Za-z0-9_]*)"',
            command
        )

        if match:
            name = match.group(1)

            if name not in BUFFERS:
                return error(line_number, "Buffer does not exist.")

            buffer = BUFFERS[name]
            content = buffer["text"]
            cursor = buffer["cursor"]

            before = content[:cursor]
            row = before.count("\n") + 1
            column = len(before.rsplit("\n", 1)[-1]) + 1

            sys.stdout.write("\033[2J\033[H")
            sys.stdout.write(content)
            sys.stdout.write("\n\nTGS TEDITOR | Ctrl+O: Save | Ctrl+X: Exit")
            sys.stdout.write(f"\033[{row};{column}H")
            sys.stdout.flush()

            i += 1
            continue

        match = re.fullmatch(r'filecreate="([^"]+)"', command)

        if match:
            try:
                target = resolve_tgs_file(match.group(1))
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch(exist_ok=False)
            except FileExistsError:
                return error(line_number, "File already exists.")
            except (OSError, ValueError) as exception:
                return error(line_number, str(exception))

            i += 1
            continue

        match = re.fullmatch(r'fileread="([^"]+)"', command)

        if match:
            try:
                target = resolve_tgs_file(match.group(1))
                variables["_last_answer"] = target.read_text(encoding="utf-8")
            except (OSError, UnicodeError, ValueError) as exception:
                return error(line_number, str(exception))

            i += 1
            continue

        match = re.fullmatch(
            r'filewrite="([^"]+)" var"([A-Za-z_][A-Za-z0-9_]*)"',
            command
        )

        if match:
            filename, variable_name = match.groups()

            if variable_name not in variables:
                return error(line_number, f"Variable '{variable_name}' does not exist.")

            try:
                target = resolve_tgs_file(filename)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(str(variables[variable_name]), encoding="utf-8")
            except (OSError, ValueError) as exception:
                return error(line_number, str(exception))

            i += 1
            continue

        match = re.fullmatch(
            r'fileappend="([^"]+)" var"([A-Za-z_][A-Za-z0-9_]*)"',
            command
        )

        if match:
            filename, variable_name = match.groups()

            if variable_name not in variables:
                return error(line_number, f"Variable '{variable_name}' does not exist.")

            try:
                target = resolve_tgs_file(filename)
                if not target.is_file():
                    return error(line_number, "File does not exist.")

                with target.open("a", encoding="utf-8") as file:
                    file.write(str(variables[variable_name]))
            except (OSError, ValueError) as exception:
                return error(line_number, str(exception))

            i += 1
            continue

        # String processing commands
        match = re.fullmatch(
            r'strlen var"([A-Za-z_][A-Za-z0-9_]*)"',
            command
        )

        if match:
            name = match.group(1)
            if name not in variables:
                return error(line_number, f"Variable '{name}' does not exist.")
            variables["_last_answer"] = len(str(variables[name]))
            i += 1
            continue

        match = re.fullmatch(
            r'charat var"([A-Za-z_][A-Za-z0-9_]*)" (\d+)',
            command
        )

        if match:
            name, position = match.groups()
            if name not in variables:
                return error(line_number, f"Variable '{name}' does not exist.")
            value = str(variables[name])
            position = int(position)
            if position >= len(value):
                return error(line_number, "Character position is out of range.")
            variables["_last_answer"] = value[position]
            i += 1
            continue

        match = re.fullmatch(
            r'substr var"([A-Za-z_][A-Za-z0-9_]*)" (\d+) (\d+)',
            command
        )

        if match:
            name, start, length = match.groups()
            if name not in variables:
                return error(line_number, f"Variable '{name}' does not exist.")
            value = str(variables[name])
            start = int(start)
            length = int(length)
            variables["_last_answer"] = value[start:start + length]
            i += 1
            continue

        match = re.fullmatch(
            r'find var"([A-Za-z_][A-Za-z0-9_]*)" "(.*)"',
            command
        )

        if match:
            name, needle = match.groups()
            if name not in variables:
                return error(line_number, f"Variable '{name}' does not exist.")
            variables["_last_answer"] = str(variables[name]).find(needle)
            i += 1
            continue

        match = re.fullmatch(
            r'split var"([A-Za-z_][A-Za-z0-9_]*)" "(.*)"',
            command
        )

        if match:
            name, delimiter = match.groups()
            if name not in variables:
                return error(line_number, f"Variable '{name}' does not exist.")
            if delimiter == "":
                return error(line_number, "Split delimiter cannot be empty.")
            variables["_last_answer"] = str(variables[name]).split(delimiter)
            i += 1
            continue

        match = re.fullmatch(
            r'getline var"([A-Za-z_][A-Za-z0-9_]*)" (\d+)',
            command
        )

        if match:
            name, position = match.groups()
            if name not in variables:
                return error(line_number, f"Variable '{name}' does not exist.")

            value = variables[name]
            items = value if isinstance(value, list) else str(value).splitlines()
            position = int(position)

            if position >= len(items):
                return error(line_number, "Line or item position is out of range.")

            variables["_last_answer"] = items[position]
            i += 1
            continue

        # Variable output
        match = re.fullmatch(
            r'varoutput="([A-Za-z_][A-Za-z0-9_]*)"',
            command
        )

        if match:
            name = match.group(1)

            if name not in variables:
                return error(line_number, f"Variable '{name}' does not exist.")

            print(variables[name])
            i += 1
            continue


        # Terminal control
        if command == "screenclear":
            sys.stdout.write("\033[2J\033[H")
            sys.stdout.flush()
            i += 1
            continue

        match = re.fullmatch(r'cursor:(\d+),(\d+)', command)

        if match:
            row, column = map(int, match.groups())

            if row < 1 or column < 1:
                return error(line_number, "Cursor coordinates must be positive.")

            sys.stdout.write(f"\033[{row};{column}H")
            sys.stdout.flush()
            i += 1
            continue

        match = re.fullmatch(r'tprint="(.*)"', command)

        if match:
            sys.stdout.write(match.group(1))
            sys.stdout.flush()
            i += 1
            continue

        match = re.fullmatch(
            r'varprint="([A-Za-z_][A-Za-z0-9_]*)"',
            command
        )

        if match:
            name = match.group(1)

            if name not in variables:
                return error(line_number, f"Variable '{name}' does not exist.")

            sys.stdout.write(str(variables[name]))
            sys.stdout.flush()
            i += 1
            continue

        # Text output
        match = re.fullmatch(r'toutput="(.*)"', command)

        if match:
            print(match.group(1))
            i += 1
            continue

        # Wait
        match = re.fullmatch(r'wait:(\d+)', command)

        if match:
            time.sleep(int(match.group(1)))
            i += 1
            continue

        # Questions and options
        match = re.fullmatch(r'ask=\["(.*)"\]', command)

        if match:
            print(match.group(1))
            options = []
            i += 1

            while i < len(lines):
                option = re.fullmatch(
                    r'option([A-Z])="(.*)"',
                    lines[i][1].strip()
                )

                if not option:
                    break

                options.append(
                    ("option" + option.group(1), option.group(2))
                )
                i += 1

            if not options:
                return error(line_number, "No options defined.")

            for number, (_, label) in enumerate(options, 1):
                print(f"{number}. {label}")

            while True:
                choice = input("Choose an option: ")

                if choice.isdigit() and 1 <= int(choice) <= len(options):
                    variables["_last_answer"] = options[int(choice) - 1][0]
                    break

                print("Invalid choice. Try again.")

            continue

        # Free-form text input
        match = re.fullmatch(r'asktext=\["(.*)"\]', command)

        if match:
            print(match.group(1))
            variables["_last_answer"] = input("> ")
            i += 1
            continue

        if command == "getanswer":
            i += 1
            continue

        # Store the last answer in a variable
        match = re.fullmatch(
            r'var="([A-Za-z_][A-Za-z0-9_]*)"',
            command
        )

        if match:
            if "_last_answer" not in variables:
                return error(line_number, "No answer to store.")

            variables[match.group(1)] = variables["_last_answer"]
            i += 1
            continue

        # Existing conditional syntax
        match = re.fullmatch(
            r'if var"([A-Za-z_][A-Za-z0-9_]*)"="(.*)"',
            command
        )

        if match:
            if i + 2 >= len(lines) or lines[i + 1][1].strip() != "then":
                return error(line_number, "Expected then.")

            if str(variables.get(match.group(1), "")) == match.group(2):
                result = execute(
                    [lines[i + 2]],
                    variables,
                    functions,
                    depth,
                    loop_depth
                )

                if result != "normal":
                    return result

            i += 3
            continue

        return error(line_number, "Unknown command.")

    return "normal"


def run_program(filename):
    path = Path(filename)

    if not path.is_file() or path.suffix != ".tgs":
        print("TGS ERROR: Invalid program file.")
        return

    try:
        source = path.read_text(encoding="utf-8").splitlines()
        lines = list(enumerate(source, start=1))
        main, functions = collect_functions(lines)
    except (OSError, ValueError) as exception:
        message = str(exception)

        if message.startswith("line "):
            print(f"TGS ERROR at {message}")
        else:
            print(f"TGS ERROR: {message}")

        return

    print(f"TGS INTERPRETER {VERSION}")
    print("-------------------------")

    result = execute(main, {}, functions)

    if result == "normal":
        print("TGS: Program finished.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: TGS run <program.tgs>")
    else:
        run_program(sys.argv[1])
