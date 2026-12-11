# TGS
Github repo for the TGS language and operating system

VIBECODERS AND AI SLOPPERS GET AWAY FROM MY PAGE

Hello! here are my socials:

Tiktok: 5tgsdev
Twitter: _H1SE
Email: firnz0622@gmail.com
these are my main ones i am most active on.

Now, about TGS.

TGS is a independent language TGSos will be written in.
currently i have uploaded the python interpreter, soon i will upgrade to a C interpreter.
currently the TGS language is in version:

1.0

And TGSos is in version:

0.7

I am developing this all by myself, so i would appreciate patience.
Here is some TGS syntax!

TGS Language — Syntax Reference
1. Output
Syntax	Description
toutput="text"	Display text
tprint="text"	Print text
varoutput	Output a variable
varprint	Print a variable
strlen var"name"	Get string length

2. Variables
var="name"


Variable reference:
var"name"


3. Input
ask=["Question"]
getanswer


Store an answer:
getanswer
var="answer"


Answer options:
optionA="First option"
optionB="Second option"


4. Conditions
if var"answer"="optionA" then
   toutput="Selected A"


- if starts a condition.
- var"name" references a variable.
- = compares values.
- then introduces the conditional body.
5. Loops
Repeat loop:
Loop 5 {
   toutput="Hello"
}


Conditional loop:
loop if var"answer"="yes" 5 {
   toutput="Running"
}


6. Functions
Define:
function greeting {
   toutput="Hello!"
}


Execute:
runfunction greeting


7. Execution control
Syntax	Description
wait:3	Wait for 3 seconds
wait	Wait operation
exit	Stop program
runsametick{}	Execute a same-tick block

Example:
runsametick{
   toutput="A"
   toutput="B"
}


8. String operations
Syntax	Description
strlen var"name"	Calculate string length

9. Important syntax rules
1. Maximum indentation: 3 spaces.
2. Use {} for supported code blocks.
3. Function declarations use function name.
4. Function execution uses runfunction name.
5. Variable references use var"name".
6. Text output uses toutput="text".
7. Conditions use if ... then.
8. Loop declarations use Loop.
9. Preserve the interpreter's exact syntax.
10. Avoid unnecessary blank lines; blank lines are reserved for separating functions and runsametick blocks in your established formatting convention.
10. Not confirmed as implemented
These should not be treated as valid language syntax without checking the interpreter:
- Arrays
- Classes and objects
- Pointers
- Imports
- Arithmetic operators
- else / elseif
- while
- for
- return
- File manipulation statements
- User-defined types
