**this file will be overwriten! **

 - Write documentation describing your app, files starting __ are ignored.

 - or add to `links.json`

## Settings

 - *activation*: <i>pid_feedbac33k_control</i>

 - *run_state*: None

 - *progress*: None

 - *profile*: Run a profile on the run to find performance problems

 - *hidden*: Hidden measurements do not load their UI and are only listed in the tree if 'show hidden' is checked.

 - *Kp*: None

 - *Ki*: None

 - *Kd*: None

 - *setpoint*: None

 - *sensor*: choose a setting that supports read_from_hardware.

 - *plant_input*: choose a setting that has a hardware_set_func

 - *timeout*: The measurement ends after a fixed time.
Used to define the <b>terminate</b> conditions <i>timeout</i> and <i>error_tol_with_timeout</i>; ignored otherwise.

 - *error*: Current relativeerror value

 - *error_tol*: Relative error tolerance used to define <b>terminate</b> condition <i>error_tol</i> and <i>error_tol_with_timeout</i>, ignored otherwise

 - *window*: The measurement terminates when the error is strictly below the specified <b>error_tol</b> for the specified window of time. Used for terminate conditions <i>error_tol</i> and <i>error_tol_with_timeout</i>. 

 - *terminate*: Condition under which pid_feedbac33k_control ends. Choices: 

<i>timeout</i>: measurement ends after a fixed time 

<i>indefinite</i>: measurement ends only when manually stopped 

<i>error_tol</i>: measurement ends when the error is below the specified <b>error_tol</b> for the specified <b>window of time</b> 

<i>error_tol_with_timeout</i>:  error_tol or timeout, whichever occurs first.

 - *min_plant_input*: An extra layer to enforce a minimum plant input value to protect your system.

 - *max_plant_input*: An extra layer to enforce a maximum plant input value to protect your system.

 - *save_h5*: None

