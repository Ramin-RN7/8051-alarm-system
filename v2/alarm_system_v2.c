//Multicore & Multiprocessor Design for Reliable Embedded Systems Assignment
//Title : Alarm System - V2
//
//AI-assisted follow-up (2026) to the original coursework firmware in ../src/alarm_system.c
//The original file is unchanged. V2 was not part of the submitted assignment.
//
//Each zone is one bit:
//  Temp1 = 0                : normal, LED off
//  Temp1 = 1 and Temp2 = 0  : alarm not yet acknowledged, LED flashing
//  Temp1 = 1 and Temp2 = 1  : alarm acknowledged, LED steady on
//
//State transitions:
//  zone input turns abnormal    -> flashing (also if the zone was acknowledged earlier)
//  zone input returns to normal -> no change, the alarm is remembered
//  acknowledge (P1.6 alone)     -> every remembered alarm becomes steady
//  reset (P1.7 alone)           -> acknowledged zones with a normal input go off,
//                                  every other zone keeps its state
//
//Hardware assumption (not tested on a board): inputs are active high, so the
//external circuit must hold all eight P1 lines low when idle. An open line reads high.


#include <reg52.h>


int Delay();									//Declaring delay function
int ReadZones();								//V2: reads the zones and remembers alarms
void ResetAlarms(int Now);						//V2: applies the reset rule


//V2: global, so that Delay() can remember alarms too
int Temp1 = 0x00;								//Remembered alarms (kept until reset)
int Temp2 = 0x00;								//Acknowledged alarms
int Previous = 0x00;							//Zone inputs at the previous reading


int ReadZones()
{
	 int Now;
	 Now = (P1 & 0x3F);
	 Temp1 = (Temp1 | Now);						//Remember every alarm
	 Temp2 = (Temp2 & ~(Now & ~Previous));		//A newly activated zone must be acknowledged again
	 Previous = Now;
	 return Now;
}

//V2: reset clears only acknowledged alarms whose input is back to normal.
//It leaves unacknowledged alarms flashing and never acknowledges one.
void ResetAlarms(int Now)
{
	 Temp1 = (Now | (Temp1 & ~Temp2));			//Keep active and unacknowledged alarms
	 Temp2 = (Temp2 & Now);						//Acknowledged ones stay only while active
}

//Our Delay Function
int Delay ()
{
	 int Shomaresh1,Shomaresh2;     //
	 for (Shomaresh1=0; Shomaresh1<200; Shomaresh1++)
	    {
		     ReadZones();						//V2: keep watching the zones while blinking
		     for (Shomaresh2=0; Shomaresh2<1600; Shomaresh2++);
	    }
	 return 0;
}
//Start of Our Main Function 
int main()
{
	//Variables
	int Check2;
	int AlarmInput;
	int Acknowledge;
	int Reset;
	
	//Initializing the Variables
	Check2 = 0xC0;
	P1 = 0xFF;                //V2: write 1s so the pins work as inputs (0 would hold them low)
	P2 = 0x00;								//Clearing Output
	
	
	
	while(1)        //Infinite Loop
	   {
		    //Check Alarm Inputs, Acknowledge & Reset with the Help of Bitwise Operators//
		    AlarmInput = ReadZones();       //Checking the zones and remembering alarms
		    Acknowledge = (P1 & Check2);    //Checking if the Acknowledge button has been activated
		    Reset = (P1 & Check2);				  //Checking if the Reset Button has been activated
		
		    //V2: also stay here while an alarm is still unacknowledged (Temp1 != Temp2).
		    //Reset does not leave this loop, so flashing goes on while the button is held
		    while (AlarmInput != 0x00 || Temp1 != Temp2)
		       {
			         //Check the Reset while alarms are shown
			         if (Reset == 0x80)
			            ResetAlarms(AlarmInput);

			         //Check for Acknowledge
			         if (Acknowledge != 0x40)
			            {
				             P2 = Temp1;						//Blinking of the zones that have error if we haven't acknowledged them
				             Delay();
				             P2 = Temp2;
			 	             Delay();
                  }
			         else
			            {
				             Temp2 = Temp1;					//Acknowledging the the error and stop all blinkings
				             P2 = Temp2;
		            	}
			
			          AlarmInput = ReadZones();
			          Acknowledge = (P1 & Check2);
			          Reset = (P1 & Check2);
			
		      }
		//Check the Reset
		
		      if (Reset == 0x80)
		         {
			          ResetAlarms(AlarmInput);     //Clearing the zones if their error has been cleared
			          P2 = Temp2;
		         }
		
    }
	
}
