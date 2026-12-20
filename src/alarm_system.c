//Multicore & Multiprocessor Design for Reliable Embedded Systems Assignment
//Title : Alarm System


//Ramin Nassiri
//Nima Baqersaqa



#include <reg52.h>




int Delay();									//Declaring delay function	




//Our Delay Function
int Delay ()
{
	 int Shomaresh1,Shomaresh2;     //
	 for (Shomaresh1=0; Shomaresh1<200; Shomaresh1++)
	    {
		     for (Shomaresh2=0; Shomaresh2<1600; Shomaresh2++);
	    }
	 return 0;
}
//Start of Our Main Function 
int main()
{
	//Variables
	int Temp1, Temp2;
	int Check1, Check2;
	int AlarmInput;
	int Acknowledge;
	int Reset;
	
	//Initializing the Variables
	Temp1 = 0x00;
	Temp2 = 0x00;
	Check1 = 0x3F;
	Check2 = 0xC0;
	P1 = 0x00;                //Clearing Input
	P2 = 0x00;								//Clearing Output
	
	
	
	while(1)        //Infinite Loop
	   {
		    //Check Alarm Inputs, Acknowledge & Reset with the Help of Bitwise Operators//
		    AlarmInput = (P1 & Check1);     //Checking if we have an alarm or not
		    Temp1 = (Temp1 | AlarmInput);   //Transfering the alarmdata to Temp1 for later use
		    Acknowledge = (P1 & Check2);    //Checking if the Acknowledge button has been activated
		    Reset = (P1 & Check2);				  //Checking if the Reset Button has been activated
		
		    while ((Reset != 0x80) && (AlarmInput != 0x00))
		       {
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
			
			          AlarmInput = (P1 & Check1);
			          Temp1 = (Temp1 | AlarmInput);
			          Acknowledge = (P1 & Check2);
			          Reset = (P1 & Check2);
			
		      }
		//Check the Reset
		
		      if (Reset == 0x80)
		         {
			          P2 = AlarmInput;     //Clearing the zones if their error has been cleared
		         }
		
	        Temp1 = AlarmInput;
	        Temp2 = Temp1;
		
    }
	
}